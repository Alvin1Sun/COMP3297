from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated

from .models import DefectReport, Product, BetaVersion, Comment
from .serializers import (
    ProductSerializer,
    BetaVersionSerializer,
    CommentSerializer,
    DefectReportCreateSerializer,
    DefectReportListSerializer,
    DefectReportDetailSerializer,
    EvaluateDefectSerializer,
)
from .permissions import IsProductOwner, IsDeveloper, IsProductOwnerOrDeveloper


class ProductViewSet(viewsets.ReadOnlyModelViewSet):
    """产品列表（通过 Django Admin 注册，此处只读）"""
    queryset = Product.objects.all()
    serializer_class = ProductSerializer
    permission_classes = [IsAuthenticated]


class BetaVersionViewSet(viewsets.ReadOnlyModelViewSet):
    """Beta 版本列表"""
    serializer_class = BetaVersionSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = BetaVersion.objects.select_related('product')
        product_param = self.request.query_params.get('product')
        if product_param:
            qs = qs.filter(product__product_id=product_param)
        return qs


class DefectReportViewSet(viewsets.ModelViewSet):
    """
    缺陷报告的完整生命周期管理。

    Sprint 1 主要流程：
        POST   /api/defects/                     → 提交新缺陷（AllowAny）
        GET    /api/defects/                     → 列表（PO / Dev）
        GET    /api/defects/{id}/                → 详情（PO / Dev）
        POST   /api/defects/{id}/evaluate/       → PO 评估（New → Open/Rejected/Duplicate）
        POST   /api/defects/{id}/assign/         → Dev 接受责任（Open → Assigned）
        POST   /api/defects/{id}/fix/            → Dev 标记已修复（Assigned → Fixed）
        POST   /api/defects/{id}/resolve/        → PO 关闭（Fixed → Resolved）
        POST   /api/defects/{id}/add_comment/    → PO 或 Dev 添加评论
    """

    # ── 权限路由 ──────────────────────────────────────────────────────────────

    def get_permissions(self):
        if self.action == 'create':
            # 被测应用提交缺陷，不需要用户登录
            return [AllowAny()]
        if self.action in ('evaluate', 'resolve'):
            return [IsAuthenticated(), IsProductOwner()]
        if self.action in ('assign', 'fix'):
            return [IsAuthenticated(), IsDeveloper()]
        # list, retrieve, add_comment
        return [IsAuthenticated(), IsProductOwnerOrDeveloper()]

    # ── 序列化器路由 ──────────────────────────────────────────────────────────

    def get_serializer_class(self):
        if self.action == 'create':
            return DefectReportCreateSerializer
        if self.action == 'list':
            return DefectReportListSerializer
        return DefectReportDetailSerializer

    # ── 查询集（根据登录用户所属产品过滤）────────────────────────────────────

    def get_queryset(self):
        user = self.request.user

        if not user or not user.is_authenticated:
            return DefectReport.objects.none()

        if user.is_staff:
            qs = DefectReport.objects.all()
        else:
            qs = DefectReport.objects.none()
            if hasattr(user, 'product_owner_profile') and user.product_owner_profile.product:
                qs = qs | DefectReport.objects.filter(
                    product=user.product_owner_profile.product
                )
            if hasattr(user, 'developer_profile') and user.developer_profile.product:
                qs = qs | DefectReport.objects.filter(
                    product=user.developer_profile.product
                )

        # 可选 query param 过滤
        status_param = self.request.query_params.get('status')
        if status_param:
            qs = qs.filter(status=status_param)

        product_param = self.request.query_params.get('product')
        if product_param:
            qs = qs.filter(product__product_id=product_param)

        return qs.select_related(
            'product', 'beta_version', 'assigned_developer__user', 'duplicate_of'
        ).prefetch_related('comments__author').order_by('-submitted_at')

    # ── Slice 1：提交缺陷报告 ─────────────────────────────────────────────────

    def create(self, request, *args, **kwargs):
        """
        [Application under test] 提交缺陷报告。
        状态自动设为 New，时间戳自动填充。
        """
        serializer = DefectReportCreateSerializer(data=request.data)
        if serializer.is_valid():
            defect = serializer.save(status=DefectReport.STATUS_NEW)
            return Response(
                DefectReportDetailSerializer(defect).data,
                status=status.HTTP_201_CREATED,
            )
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    # ── Slice 2：Product Owner 评估缺陷（New → Open / Rejected / Duplicate）──

    @action(detail=True, methods=['post'], url_path='evaluate')
    def evaluate(self, request, pk=None):
        """
        [Product Owner] 评估 New 状态的缺陷报告。
        - accept  → 记录 Severity & Priority，状态变为 Open
        - reject  → 状态变为 Rejected
        - duplicate → 链接父级报告，状态变为 Duplicate
        """
        defect = self.get_object()  # 自动进行对象级权限检查

        if defect.status != DefectReport.STATUS_NEW:
            return Response(
                {
                    'error': (
                        f'Only "New" defects can be evaluated. '
                        f'Current status: "{defect.status}".'
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        input_ser = EvaluateDefectSerializer(data=request.data)
        if not input_ser.is_valid():
            return Response(input_ser.errors, status=status.HTTP_400_BAD_REQUEST)

        vd = input_ser.validated_data
        act = vd['action']

        if act == 'accept':
            defect.severity = vd['severity']
            defect.priority = vd['priority']
            defect.status   = DefectReport.STATUS_OPEN

        elif act == 'reject':
            defect.status = DefectReport.STATUS_REJECTED

        elif act == 'duplicate':
            defect.duplicate_of = vd['duplicate_of']
            defect.status       = DefectReport.STATUS_DUPLICATE

        defect.save()
        return Response(DefectReportDetailSerializer(defect).data)

    # ── Slice 3：Developer 接受责任（Open → Assigned）────────────────────────

    @action(detail=True, methods=['post'], url_path='assign')
    def assign(self, request, pk=None):
        """
        [Developer] 接受缺陷修复责任，将自身关联到该缺陷。
        允许从 Open 或 Reopened 状态发起。
        """
        defect = self.get_object()

        allowed = [DefectReport.STATUS_OPEN, DefectReport.STATUS_REOPENED]
        if defect.status not in allowed:
            return Response(
                {
                    'error': (
                        f'Defect must be "Open" or "Reopened" to be assigned. '
                        f'Current status: "{defect.status}".'
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            developer = request.user.developer_profile
        except Exception:
            return Response(
                {'error': 'Requesting user does not have a Developer profile.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        defect.assigned_developer = developer
        defect.status             = DefectReport.STATUS_ASSIGNED
        defect.save()
        return Response(DefectReportDetailSerializer(defect).data)

    # ── Slice 3（续）：Developer 标记已修复（Assigned → Fixed）───────────────

    @action(detail=True, methods=['post'], url_path='fix')
    def fix(self, request, pk=None):
        """
        [Developer] 认为缺陷已修复，将状态改为 Fixed。
        """
        defect = self.get_object()

        if defect.status != DefectReport.STATUS_ASSIGNED:
            return Response(
                {
                    'error': (
                        f'Defect must be "Assigned" before it can be marked as Fixed. '
                        f'Current status: "{defect.status}".'
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        defect.status = DefectReport.STATUS_FIXED
        defect.save()
        return Response(DefectReportDetailSerializer(defect).data)

    # ── Slice 4：Product Owner 关闭缺陷（Fixed → Resolved）──────────────────

    @action(detail=True, methods=['post'], url_path='resolve')
    def resolve(self, request, pk=None):
        """
        [Product Owner] 验证修复成功，将状态关闭为 Resolved。
        """
        defect = self.get_object()

        if defect.status != DefectReport.STATUS_FIXED:
            return Response(
                {
                    'error': (
                        f'Defect must be "Fixed" before it can be Resolved. '
                        f'Current status: "{defect.status}".'
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        defect.status = DefectReport.STATUS_RESOLVED
        defect.save()
        return Response(DefectReportDetailSerializer(defect).data)

    # ── 附加：添加评论 ────────────────────────────────────────────────────────

    @action(detail=True, methods=['post'], url_path='add_comment')
    def add_comment(self, request, pk=None):
        """
        [Product Owner / Developer] 在缺陷报告上附加评论。
        Request body: { "text": "..." }
        """
        defect = self.get_object()

        text = request.data.get('text', '').strip()
        if not text:
            return Response(
                {'error': 'Comment text must not be empty.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        comment = Comment.objects.create(
            defect_report=defect,
            author=request.user,
            text=text,
        )
        return Response(CommentSerializer(comment).data, status=status.HTTP_201_CREATED)