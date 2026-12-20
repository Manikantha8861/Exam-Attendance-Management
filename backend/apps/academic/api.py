from uuid import UUID

from django.views.decorators.csrf import csrf_protect
from ninja import Router, Schema
from pydantic import Field

from apps.identity.audit import audit_denials
from . import services

router = Router()


class CreateIn(Schema):
    values: dict


class AvailabilityIn(Schema):
    active: bool
    version: int = Field(ge=1)
    reason: str = Field(min_length=8, max_length=500)


@router.get("/subjects")
@audit_denials("academic.subjects.read")
def subjects(request, programme_id: UUID = None, course_id: UUID = None,
             academic_year_id: UUID = None, term_id: UUID = None):
    return services.available_subjects(request, programme_id=programme_id, course_id=course_id,
                                       academic_year_id=academic_year_id, term_id=term_id)


@router.get("/catalog/{kind}")
@audit_denials("academic.catalog.read")
def catalog(request, kind: str):
    return services.list_records(request, kind)


@router.post("/catalog/{kind}")
@csrf_protect
@audit_denials("academic.catalog.create")
def create(request, kind: str, payload: CreateIn):
    return services.serialize(services.create_record(request, kind, payload.values))


@router.post("/catalog/{kind}/{record_id}/availability")
@csrf_protect
@audit_denials("academic.catalog.availability")
def availability(request, kind: str, record_id: UUID, payload: AvailabilityIn):
    return services.serialize(services.set_active(request, kind, record_id, active=payload.active,
                                                  version=payload.version, reason=payload.reason))