"""
Image ingestion and validation (FR-RAD-01..05).

* DICOM: must be a DICOM Part 10 file (128-byte preamble + "DICM" + file meta).
  Parsed with pydicom; UIDs are taken from the file so series/instances group
  correctly. A PNG preview is rendered from pixel data when possible.
* JPEG/PNG: the bytes must match the declared type and decode with Pillow.
Anything else is rejected with a reason.
"""
import hashlib
import io
import uuid
from dataclasses import dataclass, field

import numpy as np
import pydicom
from django.core.files.base import ContentFile
from PIL import Image, UnidentifiedImageError
from pydicom.errors import InvalidDicomError

from .storage import image_storage

JPEG_MAGIC = b"\xff\xd8\xff"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"

# Attributes copied into ImagingInstance.metadata. Deliberately excludes
# patient identifiers already held in the Patient record.
SAFE_DICOM_TAGS = [
    "Modality", "StudyDate", "StudyTime", "StudyDescription", "SeriesDescription", "BodyPartExamined",
    "Manufacturer", "ManufacturerModelName", "PhotometricInterpretation", "BitsStored", "PixelSpacing",
    "SliceThickness", "WindowCenter", "WindowWidth", "ViewPosition", "Laterality", "ImageType",
]


class IngestError(Exception):
    pass


@dataclass
class ParsedImage:
    file_format: str
    content_type: str
    data: bytes
    ext: str
    rows: int | None = None
    columns: int | None = None
    number_of_frames: int = 1
    study_uid: str | None = None
    series_uid: str | None = None
    sop_uid: str | None = None
    sop_class_uid: str = ""
    series_number: int | None = None
    instance_number: int | None = None
    modality: str = ""
    series_description: str = ""
    body_part: str = ""
    metadata: dict = field(default_factory=dict)
    dicom_patient_id: str = ""
    preview_png: bytes | None = None
    warnings: list[str] = field(default_factory=list)


def _jsonable(v):
    if isinstance(v, (pydicom.multival.MultiValue, list, tuple)):
        return [_jsonable(x) for x in v]
    if isinstance(v, (int, float, str)):
        return v
    return str(v)


def _to_int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _first(v):
    if isinstance(v, (pydicom.multival.MultiValue, list, tuple)):
        return v[0] if len(v) else None
    return v


def render_dicom_preview(ds) -> bytes | None:
    """8-bit PNG of the first frame, with rescale + VOI window when present."""
    if "PixelData" not in ds:
        return None
    arr = ds.pixel_array  # may raise for compressed syntaxes without a handler
    frames = int(getattr(ds, "NumberOfFrames", 1) or 1)
    spp = int(getattr(ds, "SamplesPerPixel", 1) or 1)
    if frames > 1:
        arr = arr[0]
    if spp == 3:
        img = Image.fromarray(np.asarray(arr, dtype=np.uint8), mode="RGB")
    else:
        a = arr.astype(np.float64)
        slope = float(getattr(ds, "RescaleSlope", 1) or 1)
        intercept = float(getattr(ds, "RescaleIntercept", 0) or 0)
        a = a * slope + intercept
        wc, ww = _first(getattr(ds, "WindowCenter", None)), _first(getattr(ds, "WindowWidth", None))
        if wc is not None and ww is not None and float(ww) > 0:
            lo, hi = float(wc) - float(ww) / 2, float(wc) + float(ww) / 2
        else:
            lo, hi = float(a.min()), float(a.max())
        a = np.clip((a - lo) / max(hi - lo, 1e-6), 0, 1) * 255
        if str(getattr(ds, "PhotometricInterpretation", "")).upper() == "MONOCHROME1":
            a = 255 - a
        img = Image.fromarray(a.astype(np.uint8), mode="L")
    img.thumbnail((1024, 1024))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def parse_upload(name: str, data: bytes) -> ParsedImage:
    if not data:
        raise IngestError("File is empty.")
    lower = name.lower()

    # --- DICOM Part 10 -----------------------------------------------------
    is_part10 = len(data) > 132 and data[128:132] == b"DICM"
    if is_part10 or lower.endswith((".dcm", ".dicom")):
        if not is_part10:
            raise IngestError("Not a DICOM Part 10 file (missing 128-byte preamble and 'DICM' prefix).")
        try:
            ds = pydicom.dcmread(io.BytesIO(data), force=False)
        except (InvalidDicomError, Exception) as e:  # noqa: BLE001 - any parse failure is a validation error
            raise IngestError(f"Unreadable DICOM file: {e.__class__.__name__}.") from e
        meta = getattr(ds, "file_meta", None)
        if meta is None or "TransferSyntaxUID" not in meta:
            raise IngestError("DICOM file meta information (transfer syntax) is missing.")
        for tag in ("SOPInstanceUID", "StudyInstanceUID", "SeriesInstanceUID"):
            if not getattr(ds, tag, None):
                raise IngestError(f"DICOM is missing required attribute {tag}.")
        p = ParsedImage(
            file_format="DICOM", content_type="application/dicom", data=data, ext="dcm",
            rows=_to_int(getattr(ds, "Rows", None)), columns=_to_int(getattr(ds, "Columns", None)),
            number_of_frames=_to_int(getattr(ds, "NumberOfFrames", 1)) or 1,
            study_uid=str(ds.StudyInstanceUID), series_uid=str(ds.SeriesInstanceUID),
            sop_uid=str(ds.SOPInstanceUID), sop_class_uid=str(getattr(ds, "SOPClassUID", "")),
            series_number=_to_int(getattr(ds, "SeriesNumber", None)),
            instance_number=_to_int(getattr(ds, "InstanceNumber", None)),
            modality=str(getattr(ds, "Modality", "") or ""),
            series_description=str(getattr(ds, "SeriesDescription", "") or ""),
            body_part=str(getattr(ds, "BodyPartExamined", "") or ""),
            dicom_patient_id=str(getattr(ds, "PatientID", "") or ""),
        )
        p.metadata = {t: _jsonable(getattr(ds, t)) for t in SAFE_DICOM_TAGS if getattr(ds, t, None) not in (None, "")}
        p.metadata["TransferSyntaxUID"] = str(meta.TransferSyntaxUID)
        try:
            p.preview_png = render_dicom_preview(ds)
        except Exception as e:  # noqa: BLE001
            p.warnings.append(f"Stored, but no preview could be rendered ({e.__class__.__name__}); "
                              "a compressed transfer syntax may need an extra decoder.")
        return p

    # --- JPEG / PNG ---------------------------------------------------------
    if data.startswith(JPEG_MAGIC):
        fmt, ctype, ext, pil_fmt = "JPEG", "image/jpeg", "jpg", "JPEG"
    elif data.startswith(PNG_MAGIC):
        fmt, ctype, ext, pil_fmt = "PNG", "image/png", "png", "PNG"
    else:
        raise IngestError("Unsupported file type. Upload DICOM (.dcm), JPEG or PNG.")
    if lower.endswith((".jpg", ".jpeg")) and fmt != "JPEG" or lower.endswith(".png") and fmt != "PNG":
        raise IngestError("File extension does not match its content.")
    try:
        with Image.open(io.BytesIO(data)) as im:
            if im.format != pil_fmt:
                raise IngestError("File content does not match its type.")
            im.verify()
        with Image.open(io.BytesIO(data)) as im:
            im.load()
            w, h = im.size
    except (UnidentifiedImageError, OSError, SyntaxError) as e:
        raise IngestError(f"Image is corrupt or unreadable ({e.__class__.__name__}).") from e
    return ParsedImage(file_format=fmt, content_type=ctype, data=data, ext=ext, rows=h, columns=w)


def store_bytes(clinic_id: int, study_id: int, data: bytes, ext: str) -> str:
    path = f"clinic_{clinic_id}/study_{study_id}/{uuid.uuid4().hex}.{ext}"
    return image_storage().save(path, ContentFile(data))


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
