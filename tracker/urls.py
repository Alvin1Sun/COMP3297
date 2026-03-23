from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register(r'products',       views.ProductViewSet,       basename='product')
router.register(r'beta-versions',  views.BetaVersionViewSet,   basename='betaversion')
router.register(r'defects',        views.DefectReportViewSet,  basename='defect')

urlpatterns = [
    path('', include(router.urls)),
    # DRF 可浏览 API 的登录/登出（开发便利）
    path('api-auth/', include('rest_framework.urls', namespace='rest_framework')),
]