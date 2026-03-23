from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone


class Product(models.Model):
    product_id = models.CharField(max_length=50, unique=True, help_text="产品唯一标识符")
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.product_id} – {self.name}"


class BetaVersion(models.Model):
    """Product Beta"""
    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name='beta_versions'
    )
    version_number = models.CharField(max_length=50)
    release_date = models.DateTimeField()
    expiry_date = models.DateTimeField()

    class Meta:
        unique_together = ('product', 'version_number')

    @property
    def is_active(self):
        now = timezone.now()
        return self.release_date <= now <= self.expiry_date

    def __str__(self):
        return f"{self.product.product_id} v{self.version_number}"


class ProductOwner(models.Model):
    """
    产品负责人（公司员工）。
    每位 ProductOwner 同时最多负责一个产品。
    通过 Django Admin 注册并关联 User。
    """
    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name='product_owner_profile'
    )
    product = models.OneToOneField(
        Product, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='owner'
    )

    def __str__(self):
        return f"PO: {self.user.get_full_name() or self.user.username}"


class Developer(models.Model):
    """
    开发者（公司员工）。
    每位 Developer 同时最多属于一个产品团队。
    通过 Django Admin 注册并关联 User。
    """
    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name='developer_profile'
    )
    product = models.ForeignKey(
        Product, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='developers'
    )

    def __str__(self):
        return f"Dev: {self.user.get_full_name() or self.user.username}"


class DefectReport(models.Model):
    """缺陷报告核心模型，贯穿完整生命周期"""

    STATUS_NEW              = 'New'
    STATUS_OPEN             = 'Open'
    STATUS_REJECTED         = 'Rejected'
    STATUS_DUPLICATE        = 'Duplicate'
    STATUS_ASSIGNED         = 'Assigned'
    STATUS_CANNOT_REPRODUCE = 'Cannot Reproduce'
    STATUS_FIXED            = 'Fixed'
    STATUS_REOPENED         = 'Reopened'
    STATUS_RESOLVED         = 'Resolved'

    STATUS_CHOICES = [
        (STATUS_NEW,              'New'),
        (STATUS_OPEN,             'Open'),
        (STATUS_REJECTED,         'Rejected'),
        (STATUS_DUPLICATE,        'Duplicate'),
        (STATUS_ASSIGNED,         'Assigned'),
        (STATUS_CANNOT_REPRODUCE, 'Cannot Reproduce'),
        (STATUS_FIXED,            'Fixed'),
        (STATUS_REOPENED,         'Reopened'),
        (STATUS_RESOLVED,         'Resolved'),
    ]

    # ── 严重性常量 ───────────────────────────────────────────────────────────
    SEVERITY_CRITICAL = 'Critical'
    SEVERITY_MAJOR    = 'Major'
    SEVERITY_MINOR    = 'Minor'
    SEVERITY_LOW      = 'Low'

    SEVERITY_CHOICES = [
        (SEVERITY_CRITICAL, 'Critical'),
        (SEVERITY_MAJOR,    'Major'),
        (SEVERITY_MINOR,    'Minor'),
        (SEVERITY_LOW,      'Low'),
    ]

    # ── 优先级常量 ───────────────────────────────────────────────────────────
    PRIORITY_CRITICAL = 'Critical'
    PRIORITY_HIGH     = 'High'
    PRIORITY_MEDIUM   = 'Medium'
    PRIORITY_LOW      = 'Low'

    PRIORITY_CHOICES = [
        (PRIORITY_CRITICAL, 'Critical'),
        (PRIORITY_HIGH,     'High'),
        (PRIORITY_MEDIUM,   'Medium'),
        (PRIORITY_LOW,      'Low'),
    ]

    # ── 字段 ─────────────────────────────────────────────────────────────────
    product          = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name='defect_reports'
    )
    beta_version     = models.ForeignKey(
        BetaVersion, on_delete=models.CASCADE, related_name='defect_reports'
    )
    title            = models.CharField(max_length=300)
    description      = models.TextField()
    steps_to_reproduce = models.TextField()
    tester_id        = models.CharField(max_length=100)
    tester_email     = models.EmailField(
        blank=True, null=True,
        help_text="可选；填写后将接收状态变更邮件通知"
    )
    status           = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_NEW, db_index=True
    )
    severity         = models.CharField(
        max_length=10, choices=SEVERITY_CHOICES, blank=True, null=True
    )
    priority         = models.CharField(
        max_length=10, choices=PRIORITY_CHOICES, blank=True, null=True
    )
    assigned_developer = models.ForeignKey(
        Developer, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='assigned_defects'
    )
    duplicate_of     = models.ForeignKey(
        'self', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='duplicates'
    )
    submitted_at     = models.DateTimeField(auto_now_add=True)
    updated_at       = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-submitted_at']

    def __str__(self):
        return f"[#{self.pk}] {self.title} ({self.status})"


class Comment(models.Model):
    """
    由 ProductOwner 或 Developer 在缺陷报告上附加的评论，
    用于记录决策过程和补充细节。
    """
    defect_report = models.ForeignKey(
        DefectReport, on_delete=models.CASCADE, related_name='comments'
    )
    author    = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, related_name='comments'
    )
    text      = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f"Comment on #{self.defect_report_id} by {self.author}"