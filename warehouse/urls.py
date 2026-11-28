from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register(r"users", views.UserAdminViewSet, basename="admin-users")

urlpatterns = [
    path("auth/login/", views.LoginView.as_view(), name="auth-login"),
    path("auth/me/", views.me_view, name="auth-me"),
    path("warehouse/map/", views.warehouse_map_view, name="warehouse-map"),
    path("warehouse/load/", views.load_pallet_view, name="warehouse-load"),
    path("warehouse/unload/", views.unload_pallet_view, name="warehouse-unload"),
    path("shuttle/", views.shuttle_status_view, name="shuttle-status"),
    path("auditor/dashboard/", views.auditor_dashboard_view, name="auditor-dashboard"),
    path("", include(router.urls)),
]