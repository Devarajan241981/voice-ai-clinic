from rest_framework.routers import DefaultRouter

from apps.branches.api.views import BranchViewSet, DepartmentViewSet

router = DefaultRouter()
router.register("departments", DepartmentViewSet, basename="department")
router.register("", BranchViewSet, basename="branch")

urlpatterns = router.urls
