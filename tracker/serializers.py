from rest_framework import serializers
from .models import Product, BetaVersion, ProductOwner, Developer, DefectReport, Comment


# ── 基础序列化器 ───────────────────────────────────────────────────────────────

class ProductSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = ['id', 'product_id', 'name', 'description', 'created_at']
        read_only_fields = ['id', 'created_at']


class BetaVersionSerializer(serializers.ModelSerializer):
    is_active = serializers.ReadOnlyField()
    product_name = serializers.CharField(source='product.name', read_only=True)

    class Meta:
        model = BetaVersion
        fields = [
            'id', 'product', 'product_name',
            'version_number', 'release_date', 'expiry_date', 'is_active',
        ]


class CommentSerializer(serializers.ModelSerializer):
    """评论序列化器，author 和 defect_report 由视图层注入"""
    author_name = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = Comment
        fields = ['id', 'defect_report', 'author', 'author_name', 'text', 'created_at']
        read_only_fields = ['id', 'defect_report', 'author', 'author_name', 'created_at']

    def get_author_name(self, obj):
        if obj.author:
            return obj.author.get_full_name() or obj.author.username
        return None


# ── 缺陷报告序列化器 ───────────────────────────────────────────────────────────

class DefectReportCreateSerializer(serializers.ModelSerializer):
    """
    用于被测应用提交新缺陷报告（Sprint 1 Slice 1）。
    status 自动设置为 New，submitted_at 自动填充。
    """

    class Meta:
        model = DefectReport
        fields = [
            'id',
            'product',
            'beta_version',
            'title',
            'description',
            'steps_to_reproduce',
            'tester_id',
            'tester_email',
            'status',
            'submitted_at',
        ]
        read_only_fields = ['id', 'status', 'submitted_at']

    def validate(self, data):
        # 确保 beta_version 属于指定的 product
        bv = data.get('beta_version')
        product = data.get('product')
        if bv and product and bv.product != product:
            raise serializers.ValidationError(
                "The specified beta_version does not belong to the specified product."
            )
        return data


class DefectReportListSerializer(serializers.ModelSerializer):
    """列表视图，返回概要信息"""
    product_id_str       = serializers.CharField(source='product.product_id', read_only=True)
    product_name         = serializers.CharField(source='product.name', read_only=True)
    beta_version_number  = serializers.CharField(source='beta_version.version_number', read_only=True)

    class Meta:
        model = DefectReport
        fields = [
            'id',
            'product', 'product_id_str', 'product_name',
            'beta_version', 'beta_version_number',
            'title',
            'tester_id',
            'status',
            'severity',
            'priority',
            'submitted_at',
            'updated_at',
        ]


class DefectReportDetailSerializer(serializers.ModelSerializer):
    """详情视图，包含完整信息和评论"""
    product_id_str          = serializers.CharField(source='product.product_id', read_only=True)
    product_name            = serializers.CharField(source='product.name', read_only=True)
    beta_version_number     = serializers.CharField(source='beta_version.version_number', read_only=True)
    assigned_developer_name = serializers.SerializerMethodField(read_only=True)
    duplicate_of_title      = serializers.CharField(
        source='duplicate_of.title', read_only=True, allow_null=True
    )
    comments = CommentSerializer(many=True, read_only=True)

    class Meta:
        model = DefectReport
        fields = [
            'id',
            'product', 'product_id_str', 'product_name',
            'beta_version', 'beta_version_number',
            'title',
            'description',
            'steps_to_reproduce',
            'tester_id',
            'tester_email',
            'status',
            'severity',
            'priority',
            'assigned_developer', 'assigned_developer_name',
            'duplicate_of', 'duplicate_of_title',
            'submitted_at',
            'updated_at',
            'comments',
        ]
        read_only_fields = fields  # 详情序列化器仅用于输出

    def get_assigned_developer_name(self, obj):
        if obj.assigned_developer:
            u = obj.assigned_developer.user
            return u.get_full_name() or u.username
        return None


# ── 操作专用输入序列化器 ────────────────────────────────────────────────────────

class EvaluateDefectSerializer(serializers.Serializer):
    """
    Product Owner 评估缺陷报告（New → Open / Rejected / Duplicate）。
    action: 'accept' | 'reject' | 'duplicate'
    """
    ACTION_CHOICES = [
        ('accept',    'Accept – mark as Open'),
        ('reject',    'Reject – not a true defect'),
        ('duplicate', 'Duplicate – links to an existing report'),
    ]

    action       = serializers.ChoiceField(choices=ACTION_CHOICES)
    severity     = serializers.ChoiceField(
        choices=DefectReport.SEVERITY_CHOICES, required=False, allow_blank=True
    )
    priority     = serializers.ChoiceField(
        choices=DefectReport.PRIORITY_CHOICES, required=False, allow_blank=True
    )
    duplicate_of_id = serializers.IntegerField(
        required=False, allow_null=True,
        help_text="被视为重复时，填写父级缺陷报告的 id"
    )

    def validate(self, data):
        action = data.get('action')

        if action == 'accept':
            if not data.get('severity'):
                raise serializers.ValidationError(
                    {'severity': 'severity is required when accepting a defect.'}
                )
            if not data.get('priority'):
                raise serializers.ValidationError(
                    {'priority': 'priority is required when accepting a defect.'}
                )

        if action == 'duplicate':
            dup_id = data.get('duplicate_of_id')
            if not dup_id:
                raise serializers.ValidationError(
                    {'duplicate_of_id': 'duplicate_of_id is required when marking as duplicate.'}
                )
            try:
                parent = DefectReport.objects.get(pk=dup_id)
            except DefectReport.DoesNotExist:
                raise serializers.ValidationError(
                    {'duplicate_of_id': f'DefectReport with id={dup_id} does not exist.'}
                )
            allowed_parent_statuses = [
                DefectReport.STATUS_OPEN,
                DefectReport.STATUS_ASSIGNED,
                DefectReport.STATUS_FIXED,
            ]
            if parent.status not in allowed_parent_statuses:
                raise serializers.ValidationError(
                    {
                        'duplicate_of_id': (
                            f'Cannot link to a defect with status "{parent.status}". '
                            f'Parent must be in: {allowed_parent_statuses}.'
                        )
                    }
                )
            data['duplicate_of'] = parent

        return data