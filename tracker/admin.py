from django.contrib import admin
from .models import Product, BetaVersion, ProductOwner, Developer, DefectReport, Comment


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display  = ['product_id', 'name', 'created_at']
    search_fields = ['product_id', 'name']


@admin.register(BetaVersion)
class BetaVersionAdmin(admin.ModelAdmin):
    list_display  = ['product', 'version_number', 'release_date', 'expiry_date', 'is_active']
    list_filter   = ['product']
    ordering      = ['-release_date']


@admin.register(ProductOwner)
class ProductOwnerAdmin(admin.ModelAdmin):
    list_display  = ['user', 'product']
    list_filter   = ['product']
    raw_id_fields = ['user']


@admin.register(Developer)
class DeveloperAdmin(admin.ModelAdmin):
    list_display  = ['user', 'product']
    list_filter   = ['product']
    raw_id_fields = ['user']


@admin.register(DefectReport)
class DefectReportAdmin(admin.ModelAdmin):
    list_display   = [
        'id', 'title', 'product', 'beta_version',
        'status', 'severity', 'priority', 'tester_id', 'submitted_at',
    ]
    list_filter    = ['status', 'severity', 'priority', 'product']
    search_fields  = ['title', 'tester_id', 'description']
    readonly_fields = ['submitted_at', 'updated_at']
    ordering       = ['-submitted_at']


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display  = ['id', 'defect_report', 'author', 'created_at']
    list_filter   = ['defect_report']
    raw_id_fields = ['author', 'defect_report']