"""
Roles and the capabilities they grant.

Views check capabilities, never role names, so a clinic can later get more
granular permissions without touching every view.
"""
from django.db import models


class Role(models.TextChoices):
    OWNER = "OWNER", "Owner"
    ADMIN = "ADMIN", "Administrator"
    DOCTOR = "DOCTOR", "Doctor"
    RADIOLOGIST = "RADIOLOGIST", "Radiologist"
    RECEPTIONIST = "RECEPTIONIST", "Receptionist"
    BILLING = "BILLING", "Billing staff"


class Cap:
    MANAGE_CLINIC = "manage_clinic"        # clinic info, settings, specialty config
    MANAGE_STAFF = "manage_staff"          # create staff, assign roles
    VIEW_AUDIT = "view_audit"
    FRONT_DESK = "front_desk"              # register patients, appointments, queue
    VIEW_DEMOGRAPHICS = "view_demographics"
    CLINICAL = "clinical"                  # notes, history, prescriptions, investigations
    IMAGING_UPLOAD = "imaging_upload"
    IMAGING_VIEW = "imaging_view"
    REPORT_AUTHOR = "report_author"        # draft, sign, amend radiology reports
    REPORT_RELEASE = "report_release"
    REPORT_DELIVER = "report_deliver"      # record delivery of released reports
    BILLING = "billing"


ALL_CAPS = {v for k, v in vars(Cap).items() if not k.startswith("_")}

ROLE_CAPS: dict[str, set[str]] = {
    Role.OWNER: set(ALL_CAPS),
    Role.ADMIN: {
        Cap.MANAGE_CLINIC, Cap.MANAGE_STAFF, Cap.VIEW_AUDIT, Cap.FRONT_DESK,
        Cap.VIEW_DEMOGRAPHICS, Cap.BILLING, Cap.REPORT_DELIVER,
    },
    Role.DOCTOR: {
        Cap.VIEW_DEMOGRAPHICS, Cap.CLINICAL, Cap.IMAGING_VIEW, Cap.IMAGING_UPLOAD,
    },
    Role.RADIOLOGIST: {
        Cap.VIEW_DEMOGRAPHICS, Cap.CLINICAL, Cap.IMAGING_VIEW, Cap.IMAGING_UPLOAD,
        Cap.REPORT_AUTHOR, Cap.REPORT_RELEASE, Cap.REPORT_DELIVER,
    },
    # Receptionists never get CLINICAL or IMAGING_VIEW (SRS 4.3 restriction).
    Role.RECEPTIONIST: {Cap.FRONT_DESK, Cap.VIEW_DEMOGRAPHICS},
    Role.BILLING: {Cap.BILLING, Cap.VIEW_DEMOGRAPHICS},
}


def caps_for_roles(roles: list[str]) -> set[str]:
    caps: set[str] = set()
    for r in roles:
        caps |= ROLE_CAPS.get(r, set())
    return caps
