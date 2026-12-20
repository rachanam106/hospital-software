import math
import uuid

from django.conf import settings
from django.contrib.auth import authenticate
from django.core import signing
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, Http404, HttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import HasCap, HasClinicMembership
from accounts.roles import Cap
from accounts.tenancy import has_cap, request_membership
from accounts.viewsets import TenantModelViewSet
from audit.utils import audit
from clinical.models import Investigation

from .ai import get_provider
from .ingest import IngestError, parse_upload, sha256, store_bytes
from .models import (AISuggestion, ImagingInstance, ImagingSeries, ImagingStudy, RadiologyReport,
                     ReportDelivery, ReportVersion)
from .pdf import render_report_pdf
from .serializers import (AISuggestionSerializer, ImagingInstanceSerializer, ImagingStudyDetailSerializer,
                          ImagingStudyListSerializer, RadiologyReportSerializer, ReleasedOnlyReportSerializer,
                          ReportDeliverySerializer, ReportVersionSerializer)
from .blob_storage import read_all
from .storage import image_storage
from .templates import REPORT_TEMPLATES, suggest_template

MAX_FILES_PER_UPLOAD = 200
# Each chunk must fit, with multipart overhead, under Vercel's 4.5 MB request cap.
UPLOAD_CHUNK_BYTES = 3 * 1024 * 1024
UPLOAD_SALT = "radiology.chunked-upload"
UPLOAD_TOKEN_MAX_AGE = 60 * 60


class TemplateListView(APIView):
    permission_classes = [HasClinicMembership, HasCap(Cap.IMAGING_VIEW, Cap.REPORT_AUTHOR)]

    def get(self, request):
        return Response([{"key": k, **v} for k, v in REPORT_TEMPLATES.items()])


class ImagingStudyViewSet(TenantModelViewSet):
    queryset = ImagingStudy.objects.select_related("patient", "report").all()
    action_caps = {
        "list": {Cap.IMAGING_VIEW}, "retrieve": {Cap.IMAGING_VIEW},
        "create": {Cap.IMAGING_UPLOAD}, "partial_update": {Cap.IMAGING_UPLOAD},
        "upload": {Cap.IMAGING_UPLOAD}, "cancel": {Cap.IMAGING_UPLOAD},
        "upload_start": {Cap.IMAGING_UPLOAD}, "upload_chunk": {Cap.IMAGING_UPLOAD},
        "upload_complete": {Cap.IMAGING_UPLOAD},
    }
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_serializer_class(self):
        return ImagingStudyDetailSerializer if self.action == "retrieve" else ImagingStudyListSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        p = self.request.query_params
        if p.get("patient"):
            qs = qs.filter(patient_id=p["patient"])
        if p.get("status"):
            qs = qs.filter(status__in=p["status"].split(","))
        if p.get("modality"):
            qs = qs.filter(modality=p["modality"])
        if q := p.get("search", "").strip():
            qs = qs.filter(Q(accession_number__iexact=q) | Q(patient__mrn__iexact=q)
                           | Q(patient__first_name__icontains=q) | Q(patient__last_name__icontains=q))
        return qs

    def perform_create(self, serializer):
        inv = serializer.validated_data.get("investigation")
        extra = {}
        if inv is not None:
            extra = {k: serializer.validated_data.get(k) or getattr(inv, k) for k in ("modality", "body_part")}
            extra["clinical_indication"] = serializer.validated_data.get("clinical_indication") or inv.clinical_indication
        obj = serializer.save(clinic=self.clinic, created_by=self.request.user, **extra)
        if inv is not None and inv.status == Investigation.Status.REQUESTED:
            inv.status = Investigation.Status.SCHEDULED
            inv.save(update_fields=["status", "updated_at"])
        audit(self.request, "imaging_study.create", obj, {"patient_id": obj.patient_id})

    def retrieve(self, request, *args, **kwargs):
        resp = super().retrieve(request, *args, **kwargs)
        audit(request, "imaging_study.view", self.get_object())
        return resp

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        study = self.get_object()
        if hasattr(study, "report") and study.report.versions.exists():
            raise ValidationError("A study with a signed report cannot be cancelled.")
        study.status = ImagingStudy.Status.CANCELLED
        study.save(update_fields=["status", "updated_at"])
        audit(request, "imaging_study.cancel", study)
        return Response(ImagingStudyListSerializer(study, context=self.get_serializer_context()).data)

    def _uploadable_study(self):
        study = self.get_object()
        if study.status == ImagingStudy.Status.CANCELLED:
            raise ValidationError("Study is cancelled.")
        return study

    @action(detail=True, methods=["post"], parser_classes=[MultiPartParser, FormParser])
    def upload(self, request, pk=None):
        """Upload one or more files (field name `files`). Each file is validated
        independently; the response lists accepted and rejected files.

        On Vercel a request body is capped at about 4.5 MB, so the SPA sends
        small files here in batches and larger files through the chunked
        upload-start / upload-chunk / upload-complete actions below."""
        study = self._uploadable_study()
        files = request.FILES.getlist("files")
        if not files:
            raise ValidationError({"files": "Attach at least one file."})
        if len(files) > MAX_FILES_PER_UPLOAD:
            raise ValidationError({"files": f"At most {MAX_FILES_PER_UPLOAD} files per upload."})
        series_description = (request.data.get("series_description") or "").strip()
        return self._ingest(request, study, [(f.name[:255], f.read) for f in files], series_description)

    # --- Chunked upload (for files larger than one request body) ------------
    # The upload id is a signed token bound to this study and clinic, so no
    # database table is needed and a chunk can't be attached to another study.

    def _upload_token(self, study, token):
        try:
            data = signing.loads(token or "", salt=UPLOAD_SALT, max_age=UPLOAD_TOKEN_MAX_AGE)
        except signing.BadSignature:
            raise ValidationError({"upload_id": "Invalid or expired upload id."}) from None
        if data.get("study") != study.id or data.get("clinic") != study.clinic_id:
            raise ValidationError({"upload_id": "Upload id does not belong to this study."})
        return data

    @staticmethod
    def _part_name(data, index):
        return f"tmp_uploads/clinic_{data['clinic']}/{data['key']}/{index:05d}.part"

    @action(detail=True, methods=["post"], url_path="upload-start")
    def upload_start(self, request, pk=None):
        study = self._uploadable_study()
        filename = str(request.data.get("filename") or "").strip()[:255]
        try:
            size = int(request.data.get("size"))
        except (TypeError, ValueError):
            raise ValidationError({"size": "File size is required."}) from None
        if not filename:
            raise ValidationError({"filename": "File name is required."})
        if size <= 0:
            raise ValidationError({"size": "File is empty."})
        limit = settings.MAX_UPLOAD_MB * 1024 * 1024
        if size > limit:
            raise ValidationError({"size": f"File is larger than {settings.MAX_UPLOAD_MB} MB."})
        parts = math.ceil(size / UPLOAD_CHUNK_BYTES)
        token = signing.dumps({"study": study.id, "clinic": study.clinic_id, "name": filename, "size": size,
                               "parts": parts, "key": uuid.uuid4().hex}, salt=UPLOAD_SALT)
        return Response({"upload_id": token, "chunk_size": UPLOAD_CHUNK_BYTES, "parts": parts},
                        status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="upload-chunk", parser_classes=[MultiPartParser, FormParser])
    def upload_chunk(self, request, pk=None):
        study = self._uploadable_study()
        data = self._upload_token(study, request.data.get("upload_id"))
        try:
            index = int(request.data.get("index"))
        except (TypeError, ValueError):
            raise ValidationError({"index": "Chunk index is required."}) from None
        if not 0 <= index < data["parts"]:
            raise ValidationError({"index": "Chunk index is out of range."})
        chunk = request.FILES.get("chunk")
        if chunk is None:
            raise ValidationError({"chunk": "Attach the chunk."})
        body = chunk.read()
        expected = min(UPLOAD_CHUNK_BYTES, data["size"] - index * UPLOAD_CHUNK_BYTES)
        if len(body) != expected:
            raise ValidationError({"chunk": f"Chunk {index} should be {expected} bytes, got {len(body)}."})
        storage = image_storage()
        name = self._part_name(data, index)
        if storage.exists(name):
            storage.delete(name)  # a retried chunk replaces the earlier attempt
        storage.save(name, ContentFile(body))
        return Response({"index": index, "received": len(body)})

    @action(detail=True, methods=["post"], url_path="upload-complete")
    def upload_complete(self, request, pk=None):
        study = self._uploadable_study()
        data = self._upload_token(study, request.data.get("upload_id"))
        series_description = (request.data.get("series_description") or "").strip()
        storage = image_storage()
        names = [self._part_name(data, i) for i in range(data["parts"])]
        try:
            try:
                body = b"".join(read_all(storage, n) for n in names)
            except (FileNotFoundError, OSError):
                raise ValidationError({"upload_id": "Some chunks are missing; upload the file again."}) from None
            if len(body) != data["size"]:
                raise ValidationError({"upload_id": "Uploaded size does not match; upload the file again."})
            return self._ingest(request, study, [(data["name"], lambda: body)], series_description)
        finally:
            for n in names:
                try:
                    storage.delete(n)
                except Exception:  # noqa: BLE001 - cleanup is best effort
                    pass

    def _ingest(self, request, study, items, series_description):
        accepted, rejected = [], []
        for name, read in items:
            try:
                parsed = parse_upload(name, read())
                inst = self._store_instance(study, parsed, name, series_description, request.user)
                accepted.append({"filename": name, "instance_id": inst.id, "format": inst.file_format,
                                 "warnings": parsed.warnings})
            except IngestError as e:
                rejected.append({"filename": name, "error": str(e)})

        if accepted and study.status == ImagingStudy.Status.ORDERED:
            study.status = ImagingStudy.Status.ACQUIRED
            study.save(update_fields=["status", "updated_at"])
            if study.investigation_id:
                Investigation.objects.filter(pk=study.investigation_id).exclude(
                    status__in=[Investigation.Status.COMPLETED, Investigation.Status.CANCELLED]
                ).update(status=Investigation.Status.IN_PROGRESS)
        audit(request, "imaging.upload", study, {"accepted": len(accepted), "rejected": len(rejected)})
        study.refresh_from_db()
        return Response({
            "accepted": accepted, "rejected": rejected,
            "study": ImagingStudyDetailSerializer(study, context=self.get_serializer_context()).data,
        }, status=status.HTTP_201_CREATED if accepted else status.HTTP_400_BAD_REQUEST)

    @transaction.atomic
    def _store_instance(self, study, parsed, filename, series_description, user):
        study = ImagingStudy.objects.select_for_update().get(pk=study.pk)
        warnings = parsed.warnings
        if parsed.file_format == "DICOM":
            has_dicom = ImagingInstance.objects.filter(series__study=study, file_format="DICOM").exists()
            if not has_dicom and not study.uid_from_dicom:
                study.study_instance_uid = parsed.study_uid
                study.uid_from_dicom = True
                if not study.modality and parsed.modality:
                    study.modality = parsed.modality
                if not study.body_part and parsed.body_part:
                    study.body_part = parsed.body_part
                study.save()
            elif parsed.study_uid != study.study_instance_uid:
                raise IngestError("DICOM StudyInstanceUID does not match this study. "
                                  "Create a separate study for it.")
            if parsed.dicom_patient_id and parsed.dicom_patient_id != study.patient.mrn:
                warnings.append(f"DICOM PatientID '{parsed.dicom_patient_id}' differs from MRN "
                                f"'{study.patient.mrn}'. Verify the patient before reporting.")
            series, _ = ImagingSeries.objects.get_or_create(
                study=study, series_instance_uid=parsed.series_uid,
                defaults={"clinic": study.clinic, "series_number": parsed.series_number,
                          "modality": parsed.modality, "description": parsed.series_description,
                          "body_part": parsed.body_part})
            if ImagingInstance.objects.filter(series=series, sop_instance_uid=parsed.sop_uid).exists():
                raise IngestError("This DICOM instance (SOPInstanceUID) was already uploaded.")
        else:
            desc = series_description or "Uploaded images"
            series = (ImagingSeries.objects.filter(study=study, description=desc, modality=study.modality or "OT")
                      .exclude(instances__file_format="DICOM").first())
            if series is None:
                n = (ImagingSeries.objects.filter(study=study).count()) + 1
                series = ImagingSeries.objects.create(clinic=study.clinic, study=study, series_number=n,
                                                      modality=study.modality or "OT", description=desc)
            digest = sha256(parsed.data)
            if ImagingInstance.objects.filter(series__study=study, sha256=digest).exists():
                raise IngestError("This exact image was already uploaded to this study.")

        path = store_bytes(study.clinic_id, study.id, parsed.data, parsed.ext)
        preview = ""
        if parsed.preview_png:
            preview = store_bytes(study.clinic_id, study.id, parsed.preview_png, "png")
        next_num = parsed.instance_number or (series.instances.count() + 1)
        kwargs = {"sop_instance_uid": parsed.sop_uid} if parsed.sop_uid else {}
        return ImagingInstance.objects.create(
            clinic=study.clinic, series=series, sop_class_uid=parsed.sop_class_uid,
            instance_number=next_num, file_format=parsed.file_format, storage_path=path,
            preview_path=preview, original_filename=filename, content_type=parsed.content_type,
            size_bytes=len(parsed.data), sha256=sha256(parsed.data), rows=parsed.rows,
            columns=parsed.columns, number_of_frames=parsed.number_of_frames,
            metadata=parsed.metadata, uploaded_by=user, **kwargs)


class ImagingInstanceFileView(APIView):
    """Private image retrieval (FR-RAD-06). `kind` = file | preview."""

    permission_classes = [HasClinicMembership, HasCap(Cap.IMAGING_VIEW)]

    def get(self, request, pk, kind):
        if kind not in ("file", "preview"):
            raise Http404
        clinic = request_membership(request).clinic
        inst = ImagingInstance.objects.filter(pk=pk, clinic=clinic).select_related("series__study").first()
        if inst is None:
            raise Http404
        if kind == "preview":
            path = inst.preview_path or (inst.storage_path if inst.file_format in ("JPEG", "PNG") else "")
            ctype = "image/png" if inst.preview_path else inst.content_type
            if not path:
                raise Http404("No preview available.")
        else:
            path, ctype = inst.storage_path, inst.content_type
        storage = image_storage()
        if not storage.exists(path):
            raise Http404("Image file is missing from storage.")
        audit(request, f"imaging.{kind}.view", inst, {"study_id": inst.series.study_id})
        resp = FileResponse(storage.open(path, "rb"), content_type=ctype,
                            as_attachment=(kind == "file" and inst.file_format == "DICOM"),
                            filename=inst.original_filename or None)
        resp["Cache-Control"] = "private, no-store"
        resp["X-Content-Type-Options"] = "nosniff"
        return resp


class RadiologyReportViewSet(TenantModelViewSet):
    queryset = RadiologyReport.objects.select_related("patient", "study", "author", "released_version")
    action_caps = {
        "list": {Cap.REPORT_AUTHOR, Cap.CLINICAL}, "retrieve": {Cap.REPORT_AUTHOR, Cap.CLINICAL},
        "versions": {Cap.REPORT_AUTHOR, Cap.CLINICAL}, "pdf": {Cap.REPORT_AUTHOR, Cap.CLINICAL},
        "release": {Cap.REPORT_RELEASE},
        "deliveries": {Cap.REPORT_DELIVER, Cap.REPORT_AUTHOR},
        "*": {Cap.REPORT_AUTHOR},
    }
    http_method_names = ["get", "post", "patch", "head", "options"]

    @property
    def is_author(self):
        return has_cap(self.request, Cap.REPORT_AUTHOR)

    def get_serializer_class(self):
        return RadiologyReportSerializer if self.is_author else ReleasedOnlyReportSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        if not self.is_author:
            qs = qs.filter(released_version__isnull=False)
        p = self.request.query_params
        if p.get("patient"):
            qs = qs.filter(patient_id=p["patient"])
        if p.get("status"):
            qs = qs.filter(status__in=p["status"].split(","))
        return qs

    def perform_create(self, serializer):
        study = serializer.validated_data["study"]
        tpl_key = serializer.validated_data.get("template") or suggest_template(study.modality, study.body_part)
        tpl = REPORT_TEMPLATES[tpl_key]
        defaults = {k: serializer.validated_data.get(k) or tpl["defaults"].get(k, "")
                    for k in ("technique", "findings", "impression")}
        obj = serializer.save(clinic=self.clinic, patient=study.patient, author=self.request.user,
                              template=tpl_key,
                              clinical_history=serializer.validated_data.get("clinical_history") or study.clinical_indication,
                              **defaults)
        if study.status in (ImagingStudy.Status.ORDERED, ImagingStudy.Status.ACQUIRED):
            study.status = ImagingStudy.Status.IN_REPORTING
            study.save(update_fields=["status", "updated_at"])
        audit(self.request, "report.create", obj, {"study_id": study.id})

    def retrieve(self, request, *args, **kwargs):
        resp = super().retrieve(request, *args, **kwargs)
        audit(request, "report.view", self.get_object())
        return resp

    def _confirm_password(self, request):
        pwd = request.data.get("password") or ""
        if not authenticate(request, username=request.user.username, password=pwd):
            raise ValidationError({"password": "Re-enter your password to sign."})

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def sign(self, request, pk=None):
        """Create an immutable version from the current draft (FR-RAD-13/14).
        Requires password re-entry as an electronic signature."""
        report = RadiologyReport.objects.select_for_update().get(pk=self.get_object().pk)
        if report.status not in RadiologyReport.EDITABLE:
            raise ValidationError("Only a draft or an amendment in progress can be signed.")
        if not report.findings.strip() or not report.impression.strip():
            raise ValidationError("Findings and impression are required before signing.")
        self._confirm_password(request)
        last = report.latest_version
        is_amend = report.status == RadiologyReport.Status.AMENDING
        if is_amend and last and last.content == report.content_snapshot():
            raise ValidationError("The amendment makes no changes to the signed report.")
        v = ReportVersion.objects.create(
            clinic=report.clinic, report=report, version_number=(last.version_number + 1) if last else 1,
            content=report.content_snapshot(), is_amendment=is_amend,
            amendment_reason=report.pending_amendment_reason if is_amend else "",
            ai_assisted=report.ai_assisted, signed_by=request.user)
        report.status = RadiologyReport.Status.SIGNED
        report.pending_amendment_reason = ""
        report.save()
        ImagingStudy.objects.filter(pk=report.study_id).update(status=ImagingStudy.Status.SIGNED)
        audit(request, "report.sign", report, {"version": v.version_number, "amendment": is_amend,
                                                "sha256": v.content_sha256})
        return Response(self.get_serializer(report).data)

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def release(self, request, pk=None):
        """Make the latest signed version available to clinicians and for delivery (FR-RAD-16)."""
        report = RadiologyReport.objects.select_for_update().get(pk=self.get_object().pk)
        if report.status != RadiologyReport.Status.SIGNED:
            raise ValidationError("Only a signed report can be released.")
        v = report.latest_version
        report.released_version = v
        report.released_at = timezone.now()
        report.released_by = request.user
        report.status = RadiologyReport.Status.RELEASED
        report.save()
        study = report.study
        study.status = ImagingStudy.Status.RELEASED
        study.save(update_fields=["status", "updated_at"])
        if study.investigation_id:
            inv = study.investigation
            inv.status = Investigation.Status.COMPLETED
            inv.result_text = f"Radiology report v{v.version_number}: {v.content.get('impression', '')}"
            inv.result_recorded_by = request.user
            inv.result_recorded_at = timezone.now()
            inv.save()
        audit(request, "report.release", report, {"version": v.version_number})
        return Response(self.get_serializer(report).data)

    @action(detail=True, methods=["post"])
    def amend(self, request, pk=None):
        """Re-open a signed/released report for amendment. Earlier versions stay
        intact; signing the amendment adds a new version (FR-RAD-15)."""
        report = self.get_object()
        if report.status not in (RadiologyReport.Status.SIGNED, RadiologyReport.Status.RELEASED):
            raise ValidationError("Only signed or released reports can be amended.")
        reason = (request.data.get("reason") or "").strip()
        if len(reason) < 5:
            raise ValidationError({"reason": "Give a reason for the amendment (at least 5 characters)."})
        last = report.latest_version
        for f, val in last.content.items():  # start from exactly what was signed
            setattr(report, f, val)
        report.status = RadiologyReport.Status.AMENDING
        report.pending_amendment_reason = reason
        report.save()
        audit(request, "report.amend_start", report, {"from_version": last.version_number})
        return Response(self.get_serializer(report).data)

    @action(detail=True, methods=["post"], url_path="discard-amendment")
    def discard_amendment(self, request, pk=None):
        report = self.get_object()
        if report.status != RadiologyReport.Status.AMENDING:
            raise ValidationError("No amendment in progress.")
        last = report.latest_version
        for f, val in last.content.items():
            setattr(report, f, val)
        report.status = (RadiologyReport.Status.RELEASED if report.released_version_id == last.id
                         else RadiologyReport.Status.SIGNED)
        report.pending_amendment_reason = ""
        report.save()
        audit(request, "report.amend_discard", report)
        return Response(self.get_serializer(report).data)

    @action(detail=True, methods=["get"])
    def versions(self, request, pk=None):
        report = self.get_object()
        qs = report.versions.select_related("signed_by")
        if not self.is_author and report.released_version:
            qs = qs.filter(version_number__lte=report.released_version.version_number)
        return Response(ReportVersionSerializer(qs, many=True).data)

    @action(detail=True, methods=["get"])
    def pdf(self, request, pk=None):
        """PDF of a signed version (FR-RAD-18). Default: released version for
        clinicians, latest signed version for report authors."""
        report = self.get_object()
        n = request.query_params.get("version")
        if n:
            v = report.versions.filter(version_number=n).first()
            if v is None or (not self.is_author and report.released_version and
                             v.version_number > report.released_version.version_number):
                raise Http404
        else:
            v = report.latest_version if self.is_author else report.released_version
        if v is None:
            raise ValidationError("The report has no signed version yet.")
        pdf = render_report_pdf(report, v)
        audit(request, "report.pdf", report, {"version": v.version_number})
        resp = HttpResponse(pdf, content_type="application/pdf")
        resp["Content-Disposition"] = (f'inline; filename="report-{report.study.accession_number}'
                                       f'-v{v.version_number}.pdf"')
        resp["Cache-Control"] = "private, no-store"
        return resp

    @action(detail=True, methods=["get", "post"])
    def deliveries(self, request, pk=None):
        report = self.get_object()
        if request.method == "GET":
            return Response(ReportDeliverySerializer(report.deliveries.select_related("version", "report__study", "report__patient"), many=True).data)
        if not report.released_version_id:
            raise ValidationError("Only released reports can be delivered.")
        s = ReportDeliverySerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.save(clinic=report.clinic, report=report, version=report.released_version, created_by=request.user)
        audit(request, "report.delivery.create", report, {"delivery_id": d.id, "method": d.method})
        return Response(ReportDeliverySerializer(d).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="ai-suggest")
    def ai_suggest(self, request, pk=None):
        report = self.get_object()
        if report.status not in RadiologyReport.EDITABLE:
            raise ValidationError("AI suggestions are only available while drafting.")
        provider = get_provider()
        sug = AISuggestion.objects.create(clinic=report.clinic, report=report, provider=provider.name,
                                          suggestion=provider.suggest(report), requested_by=request.user)
        audit(request, "report.ai_suggest", report, {"suggestion_id": sug.id, "provider": provider.name})
        return Response(AISuggestionSerializer(sug).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path=r"ai-suggestions/(?P<sid>\d+)/review")
    def ai_review(self, request, pk=None, sid=None):
        """Radiologist applies selected fields of a suggestion to the draft, or rejects it."""
        report = self.get_object()
        sug = report.ai_suggestions.filter(pk=sid).first()
        if sug is None:
            raise Http404
        if sug.status != AISuggestion.Status.PENDING_REVIEW:
            raise ValidationError("Suggestion already reviewed.")
        decision = request.data.get("decision")
        if decision == "reject":
            sug.status = AISuggestion.Status.REJECTED
        elif decision == "apply":
            if report.status not in RadiologyReport.EDITABLE:
                raise ValidationError("Report is not editable.")
            fields = [f for f in request.data.get("fields", []) if f in ("technique", "findings", "impression")]
            if not fields:
                raise ValidationError({"fields": "Choose which fields to apply."})
            for f in fields:
                setattr(report, f, sug.suggestion.get(f, ""))
            report.ai_assisted = True
            report.save()
            sug.status = AISuggestion.Status.APPLIED
        else:
            raise ValidationError({"decision": "Use 'apply' or 'reject'."})
        sug.reviewed_by = request.user
        sug.reviewed_at = timezone.now()
        sug.save()
        audit(request, f"report.ai_{decision}", report, {"suggestion_id": sug.id})
        return Response({"suggestion": AISuggestionSerializer(sug).data,
                         "report": self.get_serializer(report).data})


class ReportDeliveryViewSet(TenantModelViewSet):
    """Clinic-wide delivery tracker. Metadata only; no report content."""

    queryset = ReportDelivery.objects.select_related("version", "report__study", "report__patient")
    serializer_class = ReportDeliverySerializer
    action_caps = {"*": {Cap.REPORT_DELIVER, Cap.REPORT_AUTHOR}}
    http_method_names = ["get", "patch", "head", "options"]

    def get_queryset(self):
        qs = super().get_queryset()
        if s := self.request.query_params.get("status"):
            qs = qs.filter(status__in=s.split(","))
        return qs

    def perform_update(self, serializer):
        allowed = {"status", "notes", "recipient"}
        extra = set(serializer.validated_data) - allowed
        if extra:
            raise ValidationError(f"Cannot change: {sorted(extra)}")
        super().perform_update(serializer)
