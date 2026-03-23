from rest_framework import permissions


class IsProductOwner(permissions.BasePermission):
    """
    仅允许拥有 ProductOwner profile 的用户执行操作。
    对象级别权限确保只能操作自己负责产品的缺陷。
    """
    message = 'Only the Product Owner for this product may perform this action.'

    def has_permission(self, request, view):
        return (
            request.user and
            request.user.is_authenticated and
            hasattr(request.user, 'product_owner_profile')
        )

    def has_object_permission(self, request, view, obj):
        # staff 用户拥有全部权限（方便管理员操作）
        if request.user.is_staff:
            return True
        try:
            owner_product = request.user.product_owner_profile.product
            report_product = getattr(obj, 'product', None)
            return owner_product is not None and owner_product == report_product
        except Exception:
            return False


class IsDeveloper(permissions.BasePermission):
    """
    仅允许拥有 Developer profile 的用户执行操作。
    对象级别权限确保只能操作自己所在产品团队的缺陷。
    """
    message = 'Only a Developer assigned to this product may perform this action.'

    def has_permission(self, request, view):
        return (
            request.user and
            request.user.is_authenticated and
            hasattr(request.user, 'developer_profile')
        )

    def has_object_permission(self, request, view, obj):
        if request.user.is_staff:
            return True
        try:
            dev_product = request.user.developer_profile.product
            report_product = getattr(obj, 'product', None)
            return dev_product is not None and dev_product == report_product
        except Exception:
            return False


class IsProductOwnerOrDeveloper(permissions.BasePermission):
    """
    允许 ProductOwner 或 Developer 访问（只读类操作）。
    """
    message = 'Only Product Owners or Developers may access this resource.'

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.user.is_staff:
            return True
        return (
            hasattr(request.user, 'product_owner_profile') or
            hasattr(request.user, 'developer_profile')
        )

    def has_object_permission(self, request, view, obj):
        if request.user.is_staff:
            return True
        report_product = getattr(obj, 'product', None)
        user = request.user
        if hasattr(user, 'product_owner_profile'):
            if user.product_owner_profile.product == report_product:
                return True
        if hasattr(user, 'developer_profile'):
            if user.developer_profile.product == report_product:
                return True
        return False