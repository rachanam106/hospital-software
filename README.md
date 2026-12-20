# ClinicOS: Multi-Specialty Clinic Management System + EMR (radiology-first)

MTech project prototype built from the master SRS v1.0. A cloud, multi-tenant
modular monolith: Django + DRF + PostgreSQL backend, React + TypeScript + Vite
frontend.

> **Demo system. Synthetic data only.** Never upload real patient records or
> medical images to the demo deployment (SRS 10.5).

## What is implemented

| SRS area | Status | Where |
|---|---|---|
| Session auth, login/logout, CSRF (incl. on login), `/auth/me/`, password change, forced change on first login | Done | `backend/accounts/` |
| Multi-tenant isolation (every query scoped to the active clinic, clinic never taken from the client) | Done | `accounts/tenancy.py`, `accounts/viewsets.py` |
| RBAC: Owner, Admin, Doctor, Radiologist, Receptionist, Billing (capability-based, multiple roles per user) | Done | `accounts/roles.py` |
| Receptionist cannot see diagnoses, notes, prescriptions, history, images or reports | Done + tested | `tests/test_auth_tenancy.py` |
| Private owner bootstrap (no public signup, duplicate-safe, forced password change) | Done | `manage.py bootstrap_clinic` |
| Staff management, role assignment, deactivate | Done | `/staff/` |
| 8 specialties as configuration (dashboards, consultation fields, investigation types, modules) + setup wizard | Done | `accounts/specialties.py`, Settings page |
| Patients: registration, search (name/phone/MRN), per-clinic MRN, medical history (clinical only), longitudinal record | Done | `backend/patients/` |
| Appointments, check-in, walk-ins, queue numbers, visit status with enforced transitions | Done | `backend/scheduling/` |
| Consultations with specialty fields, finalize/lock, prescriptions (+PDF), investigations + results | Done | `backend/clinical/` |
| Imaging: JPEG/PNG/DICOM Part 10 upload, pydicom validation, Study/Series/Instance from DICOM UIDs, duplicate + UID-mismatch rejection, patient-ID mismatch warning | Done + tested | `radiology/ingest.py` |
| Private image storage and authenticated retrieval (original + PNG preview rendered from DICOM pixel data) | Done | `radiology/storage.py` |
| Basic web viewer (brightness/contrast/zoom/invert) | Done | `StudyDetail.tsx` |
| OHIF viewer | Planned (not integrated) | see Roadmap |
| Structured reports with modality templates (XR chest, XR MSK, CT brain, US abdomen, US obstetric, MRI knee, mammography) | Done | `radiology/templates.py` |
| Signing (password re-entry), immutable versions with SHA-256 integrity hash, amendments with reason (never overwrite), release, version history | Done + tested | `radiology/views.py`, `models.py` |
| Radiology PDF per version (amended / superseded banners) | Done | `radiology/pdf.py` |
| Delivery tracking (per released version, flags superseded deliveries) | Done | `/radiology/deliveries/` |
| AI assist: suggestions stored for review, applied only by the radiologist, never auto-signed, recorded on the version | Done (offline template provider; pluggable) | `radiology/ai.py` |
| Billing: service catalogue, bills, discount, issue, cash/UPI/card payments, partial payments, overpayment guard, PDF, summaries | Done + tested | `backend/billing/` |
| Audit log (append-only, per clinic, admin-only view; logins, views of records, signing, payments...) | Done | `backend/audit/` |
| Vercel → Render API proxy (same-origin, so cookies + CSRF just work) | Config done | `frontend/vercel.json` |

## Run locally

Requirements: Python 3.12+, Node 20+.

```bash
# backend
cd backend
python -m venv ../.venv && source ../.venv/bin/activate   # Windows: ..\.venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo          # synthetic clinic, one user per role
python manage.py runserver          # http://127.0.0.1:8000

# frontend (new terminal)
cd frontend
npm install
npm run dev                          # http://localhost:5173 (proxies /api to Django)
```

Demo users (password `Demo-Clinic-2026!`, or `--password` / `DEMO_PASSWORD`):
`demo_owner`, `demo_admin`, `demo_doctor`, `demo_radiologist`, `demo_reception`, `demo_billing`.

Instead of `seed_demo`, provision a real first clinic privately:

```bash
python manage.py bootstrap_clinic --clinic-name "My Clinic" --specialty radiology --username owner
```

### Tests

```bash
cd backend && python manage.py test tests
```

22 tests cover CSRF on login, forced password change, cross-tenant access,
receptionist and billing restrictions, the appointment → queue → consultation
flow, DICOM/PNG/JPEG validation and rejection, private image retrieval, the full
report lifecycle (draft → AI suggest → sign → release → amend → re-sign →
release, PDFs, immutability) and billing.

## Deploy (demo)

**Backend on Render.** Use `render.yaml` (Blueprint) or create a Python web
service with root `backend`, build `./build.sh`, start
`gunicorn config.wsgi:application --bind 0.0.0.0:$PORT`. Set
`DJANGO_CSRF_TRUSTED_ORIGINS` to your Vercel URL. Then in the Render shell run
`python manage.py bootstrap_clinic ...` (or `seed_demo` for a demo).

**Frontend on Vercel.** Root `frontend`, framework Vite. Edit `vercel.json` and
replace `YOUR-RENDER-SERVICE` with your Render hostname. The browser only talks
to the Vercel origin; Vercel forwards `/api/*` to Render, so the session and CSRF
cookies are first-party and no CORS setup is needed.

**Storage caveat.** Render's free disk is ephemeral: uploaded images vanish on
redeploy. For anything beyond a demo set `RADIOLOGY_STORAGE_BACKEND` to a
private object store (e.g. `django-storages` S3) or attach a Render disk and set
`PRIVATE_MEDIA_ROOT`.

## API overview (`/api/v1/`)

`auth/csrf|login|logout|me|change-password|switch-clinic` · `clinic/` ·
`specialties/` · `dashboard/` · `staff/` (+`doctors/`) · `patients/` (+`{id}/history/`, `{id}/record/`) ·
`appointments/` (+`check-in`, `cancel`, `no-show`) · `visits/` (+`status`) ·
`consultations/` (+`finalize`) · `prescriptions/` (+`pdf`) · `investigations/` (+`status`, `result`) ·
`radiology/studies/` (+`upload`, `cancel`) · `radiology/instances/{id}/file|preview/` ·
`radiology/templates/` · `radiology/reports/` (+`sign`, `release`, `amend`, `discard-amendment`,
`versions`, `pdf`, `deliveries`, `ai-suggest`, `ai-suggestions/{id}/review`) · `radiology/deliveries/` ·
`billing/services/` · `billing/bills/` (+`issue`, `cancel`, `payments`, `pdf`) · `billing/summary/` · `audit-events/`

## Roadmap (not done yet)

1. OHIF viewer: add DICOMweb (QIDO/WADO) endpoints over the existing Study/Series/Instance model and embed OHIF.
2. Durable private object storage for images, backups.
3. A real AI provider behind `radiology/ai.py` (keeps the same human-review flow).
4. Notifications (appointment reminders, report ready).
5. Branch-level scoping (the `Branch` model exists).
6. Login rate limiting and session management screens.
