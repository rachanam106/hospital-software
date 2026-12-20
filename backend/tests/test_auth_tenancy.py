from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client

from accounts.models import Clinic, Membership, User
from audit.models import AuditEvent

from .helpers import PWD, BaseAPITest


class AuthTests(BaseAPITest):
    def test_login_requires_csrf_and_works_with_token(self):
        c = Client(enforce_csrf_checks=True)
        r = c.post("/api/v1/auth/login/", {"username": "doctor", "password": PWD}, content_type="application/json")
        self.assertEqual(r.status_code, 403)  # no CSRF token
        c.get("/api/v1/auth/csrf/")
        token = c.cookies["csrftoken"].value
        r = c.post("/api/v1/auth/login/", {"username": "doctor", "password": PWD},
                   content_type="application/json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(r.status_code, 200, r.content)
        body = r.json()
        self.assertEqual(body["roles"], ["DOCTOR"])
        self.assertIn("clinical", body["capabilities"])
        self.assertEqual(body["clinic"]["name"], "Clinic A")
        # state-changing request without token is rejected once logged in
        r = c.post("/api/v1/patients/", {"first_name": "X"}, content_type="application/json")
        self.assertEqual(r.status_code, 403)
        r = c.get("/api/v1/auth/me/")
        self.assertEqual(r.json()["username"], "doctor")
        token = c.cookies["csrftoken"].value
        self.assertEqual(c.post("/api/v1/auth/logout/", HTTP_X_CSRFTOKEN=token).status_code, 204)
        self.assertEqual(c.get("/api/v1/auth/me/").status_code, 403)

    def test_bad_login_is_audited(self):
        c = Client()
        r = c.post("/api/v1/auth/login/", {"username": "doctor", "password": "nope"}, content_type="application/json")
        self.assertEqual(r.status_code, 400)
        self.assertTrue(AuditEvent.objects.filter(action="auth.login_failed").exists())

    def test_unauthenticated_rejected(self):
        self.assertEqual(Client().get("/api/v1/patients/").status_code, 403)

    def test_forced_password_change(self):
        u = self.mk_user("newbie", self.clinic_a, ["RECEPTIONIST"], must_change=True)
        c = self.client_for(u)
        self.assertEqual(c.get("/api/v1/patients/").status_code, 403)
        self.assertTrue(c.get("/api/v1/auth/me/").json()["must_change_password"])
        r = c.post("/api/v1/auth/change-password/", {"current_password": PWD, "new_password": "short"}, format="json")
        self.assertEqual(r.status_code, 400)
        r = c.post("/api/v1/auth/change-password/",
                   {"current_password": PWD, "new_password": "An0ther-Good-Passw0rd"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(c.get("/api/v1/patients/").status_code, 200)


class TenantIsolationTests(BaseAPITest):
    def test_cross_tenant_patient_access_blocked(self):
        p = self.mk_patient()
        cb = self.client_for(self.doctor_b)
        self.assertEqual(cb.get(f"/api/v1/patients/{p['id']}/").status_code, 404)
        self.assertEqual(cb.get("/api/v1/patients/").json()["count"], 0)
        self.assertEqual(cb.get(f"/api/v1/patients/{p['id']}/history/").status_code, 404)
        # cannot attach clinic A's patient to a clinic B visit or consultation
        r = cb.post("/api/v1/visits/", {"patient": p["id"], "doctor": self.doctor_b.id}, format="json")
        self.assertEqual(r.status_code, 400)
        r = cb.post("/api/v1/consultations/", {"patient": p["id"]}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_clinic_cannot_be_set_by_client(self):
        c = self.client_for(self.reception)
        r = c.post("/api/v1/patients/", {"first_name": "Z", "clinic": self.clinic_b.id}, format="json")
        self.assertEqual(r.status_code, 201)
        from patients.models import Patient
        self.assertEqual(Patient.objects.get(pk=r.json()["id"]).clinic, self.clinic_a)

    def test_mrn_sequences_are_per_clinic(self):
        a = self.mk_patient()
        b = self.mk_patient(client=self.client_for(self.doctor_b))
        self.assertEqual(a["mrn"], "P-000001")
        self.assertEqual(b["mrn"], "P-000001")

    def test_doctor_must_belong_to_clinic(self):
        p = self.mk_patient()
        r = self.client_for(self.reception).post("/api/v1/visits/", {"patient": p["id"], "doctor": self.doctor_b.id},
                                                 format="json")
        self.assertEqual(r.status_code, 400)


class RBACTests(BaseAPITest):
    def test_receptionist_cannot_access_clinical_data(self):
        p = self.mk_patient()
        c = self.client_for(self.reception)
        for url in [f"/api/v1/patients/{p['id']}/history/", f"/api/v1/patients/{p['id']}/record/",
                    "/api/v1/consultations/", "/api/v1/prescriptions/", "/api/v1/investigations/",
                    "/api/v1/radiology/studies/", "/api/v1/radiology/reports/", "/api/v1/audit-events/",
                    "/api/v1/billing/bills/"]:
            self.assertEqual(c.get(url).status_code, 403, url)
        detail = c.get(f"/api/v1/patients/{p['id']}/").json()
        for forbidden in ("allergies", "medical_history", "diagnosis"):
            self.assertNotIn(forbidden, detail)

    def test_billing_cannot_access_clinical_but_can_bill(self):
        c = self.client_for(self.billing)
        self.assertEqual(c.get("/api/v1/consultations/").status_code, 403)
        self.assertEqual(c.get("/api/v1/billing/bills/").status_code, 200)

    def test_doctor_cannot_manage_staff_or_see_audit(self):
        c = self.client_for(self.doctor)
        self.assertEqual(c.get("/api/v1/staff/").status_code, 403)
        self.assertEqual(c.get("/api/v1/audit-events/").status_code, 403)
        self.assertEqual(c.get("/api/v1/staff/doctors/").status_code, 200)

    def test_admin_creates_staff_with_forced_password_change(self):
        c = self.client_for(self.admin)
        r = c.post("/api/v1/staff/", {"username": "nurse1", "roles": ["RECEPTIONIST"],
                                      "temporary_password": "Temp-Passw0rd-123"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertTrue(User.objects.get(username="nurse1").must_change_password)
        r = c.post("/api/v1/staff/", {"username": "boss2", "roles": ["OWNER"],
                                      "temporary_password": "Temp-Passw0rd-123"}, format="json")
        self.assertEqual(r.status_code, 400)  # only owners grant OWNER
        self.assertEqual(c.get("/api/v1/audit-events/").status_code, 200)

    def test_owner_configures_specialty(self):
        c = self.client_for(self.owner)
        r = c.patch("/api/v1/clinic/", {"specialty": "dentistry", "setup_completed": True}, format="json")
        self.assertEqual(r.status_code, 200)
        me = c.get("/api/v1/auth/me/").json()
        self.assertEqual(me["specialty_config"]["key"], "dentistry")
        self.assertEqual(self.client_for(self.doctor).patch("/api/v1/clinic/", {"name": "x"}, format="json").status_code, 403)


class BootstrapTests(BaseAPITest):
    def test_bootstrap_refuses_when_clinic_exists(self):
        with self.assertRaises(CommandError):
            call_command("bootstrap_clinic", "--clinic-name", "X", "--username", "o2", stdout=StringIO())

    def test_bootstrap_fresh(self):
        Membership.objects.all().delete()
        Clinic.objects.all().delete()
        out = StringIO()
        call_command("bootstrap_clinic", "--clinic-name", "Fresh", "--username", "founder",
                     "--specialty", "orthopaedics", stdout=out)
        u = User.objects.get(username="founder")
        self.assertTrue(u.must_change_password)
        m = Membership.objects.get(user=u)
        self.assertEqual(m.roles, ["OWNER"])
        self.assertEqual(m.clinic.specialty, "orthopaedics")
        self.assertIn("Temporary password", out.getvalue())
