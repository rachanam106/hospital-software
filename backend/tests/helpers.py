import io

import numpy as np
from django.test import TestCase, override_settings
from PIL import Image
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import ExplicitVRLittleEndian, SecondaryCaptureImageStorage, generate_uid
from rest_framework.test import APIClient

from accounts.models import Clinic, Membership, User
from accounts.roles import Role

PWD = "Str0ng-Test-Passw0rd!"


def make_dicom(study_uid=None, series_uid=None, patient_id="P-000001", modality="CR", rows=64, cols=64) -> bytes:
    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = SecondaryCaptureImageStorage
    meta.MediaStorageSOPInstanceUID = generate_uid()
    meta.TransferSyntaxUID = ExplicitVRLittleEndian
    ds = Dataset()
    ds.file_meta = meta
    ds.SOPClassUID = SecondaryCaptureImageStorage
    ds.SOPInstanceUID = meta.MediaStorageSOPInstanceUID
    ds.StudyInstanceUID = study_uid or generate_uid()
    ds.SeriesInstanceUID = series_uid or generate_uid()
    ds.PatientID = patient_id
    ds.PatientName = "Synthetic^Patient"
    ds.Modality = modality
    ds.SeriesNumber = 1
    ds.InstanceNumber = 1
    ds.BodyPartExamined = "CHEST"
    ds.Rows, ds.Columns = rows, cols
    ds.SamplesPerPixel = 1
    ds.PhotometricInterpretation = "MONOCHROME2"
    ds.BitsAllocated = 16
    ds.BitsStored = 12
    ds.HighBit = 11
    ds.PixelRepresentation = 0
    ds.PixelData = (np.arange(rows * cols, dtype=np.uint16) % 4096).tobytes()
    buf = io.BytesIO()
    ds.save_as(buf, enforce_file_format=True)
    return buf.getvalue()


def make_png(color=(120, 120, 120)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), color).save(buf, format="PNG")
    return buf.getvalue()


def make_jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), (10, 200, 30)).save(buf, format="JPEG")
    return buf.getvalue()


class BaseAPITest(TestCase):
    """Two clinics (A and B) with one user per role in clinic A."""

    @classmethod
    def setUpTestData(cls):
        cls.clinic_a = Clinic.objects.create(name="Clinic A", specialty="radiology")
        cls.clinic_b = Clinic.objects.create(name="Clinic B", specialty="general_medicine")
        cls.owner = cls.mk_user("owner", cls.clinic_a, [Role.OWNER])
        cls.admin = cls.mk_user("admin", cls.clinic_a, [Role.ADMIN])
        cls.doctor = cls.mk_user("doctor", cls.clinic_a, [Role.DOCTOR])
        cls.radiologist = cls.mk_user("rad", cls.clinic_a, [Role.RADIOLOGIST])
        cls.reception = cls.mk_user("reception", cls.clinic_a, [Role.RECEPTIONIST])
        cls.billing = cls.mk_user("billing", cls.clinic_a, [Role.BILLING])
        cls.doctor_b = cls.mk_user("doctor_b", cls.clinic_b, [Role.DOCTOR, Role.ADMIN])

    @staticmethod
    def mk_user(username, clinic, roles, must_change=False):
        u = User.objects.create_user(username=username, password=PWD, must_change_password=must_change,
                                     first_name=username.title())
        Membership.objects.create(user=u, clinic=clinic, roles=roles)
        return u

    def client_for(self, user) -> APIClient:
        c = APIClient()
        c.force_authenticate(user)
        return c

    def mk_patient(self, client=None, **kw):
        c = client or self.client_for(self.reception)
        data = {"first_name": "Asha", "last_name": "Rao", "sex": "F", "phone": "9000000001", **kw}
        r = c.post("/api/v1/patients/", data, format="json")
        assert r.status_code == 201, r.content
        return r.json()


def temp_media(tmpdir):
    return override_settings(PRIVATE_MEDIA_ROOT=tmpdir)
