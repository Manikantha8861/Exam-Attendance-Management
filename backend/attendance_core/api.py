from django.conf import settings
from ninja import NinjaAPI
from ninja.security import SessionAuth

from apps.identity.api import router as identity_router

api = NinjaAPI(
    title="ADMIEZO Attendance",
    version="1.0",
    auth=SessionAuth(),
    urls_namespace="attendance_api",
    docs_url=None,
)
from apps.exam_allocation.session_lifecycle import AllocationUsabilityError


@api.exception_handler(AllocationUsabilityError)
def allocation_usability_error(request, exc):
    return api.create_response(request, {"detail": exc.message, "issues": exc.issues}, status=exc.status_code)
api.add_router("/v1/auth", identity_router)

from apps.academic.api import router as academic_router

api.add_router("/v1/academic", academic_router)

from apps.student_registry.api import router as registry_router

api.add_router("/v1/registry", registry_router)

from apps.exam_allocation.api import router as allocation_router
api.add_router("/v1/allocation", allocation_router)

from apps.physical_qr.api import router as physical_qr_router
api.add_router("/v1/physical-qr", physical_qr_router)
