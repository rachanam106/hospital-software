from .helpers import BaseAPITest


class FrontDeskFlowTests(BaseAPITest):
    def test_appointment_checkin_queue_and_transitions(self):
        p = self.mk_patient()
        rc = self.client_for(self.reception)
        r = rc.post("/api/v1/appointments/", {"patient": p["id"], "doctor": self.doctor.id,
                                              "scheduled_at": "2030-01-01T10:00:00+05:30"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        appt = r.json()
        r = rc.post(f"/api/v1/appointments/{appt['id']}/check-in/")
        self.assertEqual(r.status_code, 201)
        visit = r.json()
        self.assertEqual(visit["status"], "WAITING")
        self.assertEqual(visit["queue_number"], 1)
        # walk-in gets the next queue number
        w = rc.post("/api/v1/visits/", {"patient": p["id"], "doctor": self.doctor.id}, format="json").json()
        self.assertEqual(w["visit_type"], "WALK_IN")
        self.assertEqual(w["queue_number"], 2)
        # invalid transition
        r = rc.post(f"/api/v1/visits/{visit['id']}/status/", {"status": "CHECKED_IN"}, format="json")
        self.assertEqual(r.status_code, 400)
        dc = self.client_for(self.doctor)
        self.assertEqual(dc.get("/api/v1/visits/?mine=1&active=1").json()["count"], 2)
        self.assertEqual(dc.post(f"/api/v1/visits/{visit['id']}/status/", {"status": "IN_CONSULTATION"},
                                 format="json").status_code, 200)
        self.assertEqual(dc.post(f"/api/v1/visits/{visit['id']}/status/", {"status": "COMPLETED"},
                                 format="json").status_code, 200)
        self.assertEqual(rc.get(f"/api/v1/appointments/{appt['id']}/").json()["status"], "COMPLETED")


class ClinicalFlowTests(BaseAPITest):
    def test_consultation_prescription_investigation(self):
        p = self.mk_patient()
        rc, dc = self.client_for(self.reception), self.client_for(self.doctor)
        v = rc.post("/api/v1/visits/", {"patient": p["id"], "doctor": self.doctor.id}, format="json").json()
        r = dc.post("/api/v1/consultations/", {"patient": p["id"], "visit": v["id"], "chief_complaint": "Cough",
                                               "observations": {"bp": "120/80"}, "diagnosis": "URTI"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        c = r.json()
        self.assertEqual(dc.post("/api/v1/consultations/", {"patient": p["id"], "visit": v["id"]},
                                 format="json").status_code, 400)  # one per visit
        r = dc.post("/api/v1/prescriptions/", {"patient": p["id"], "consultation": c["id"], "items": [
            {"medicine": "Paracetamol 500mg", "dosage": "1 tab", "frequency": "TDS", "duration": "3 days"}]},
            format="json")
        self.assertEqual(r.status_code, 201, r.content)
        rx = r.json()
        pdf = dc.get(f"/api/v1/prescriptions/{rx['id']}/pdf/")
        self.assertEqual(pdf["Content-Type"], "application/pdf")
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        r = dc.post("/api/v1/investigations/", {"patient": p["id"], "consultation": c["id"], "category": "LAB",
                                                "test_name": "CBC"}, format="json")
        self.assertEqual(r.status_code, 201)
        inv = r.json()
        r = dc.post(f"/api/v1/investigations/{inv['id']}/result/", {"result_text": "Hb 13.2"}, format="json")
        self.assertEqual(r.json()["status"], "COMPLETED")
        dc.post(f"/api/v1/consultations/{c['id']}/finalize/")
        self.assertEqual(dc.patch(f"/api/v1/consultations/{c['id']}/", {"diagnosis": "x"}, format="json").status_code, 400)
        rec = dc.get(f"/api/v1/patients/{p['id']}/record/").json()
        self.assertEqual(len(rec["consultations"]), 1)
        self.assertEqual(len(rec["prescriptions"]), 1)
        dc.patch(f"/api/v1/patients/{p['id']}/history/", {"allergies": "Penicillin"}, format="json")
        self.assertEqual(dc.get(f"/api/v1/patients/{p['id']}/history/").json()["allergies"], "Penicillin")


class BillingTests(BaseAPITest):
    def test_bill_issue_payments_summary(self):
        p = self.mk_patient()
        oc, bc = self.client_for(self.owner), self.client_for(self.billing)
        svc = oc.post("/api/v1/billing/services/", {"name": "Consultation", "price": "500.00",
                                                    "category": "Consultation"}, format="json").json()
        r = bc.post("/api/v1/billing/bills/", {"patient": p["id"], "discount": "50", "items": [
            {"service": svc["id"], "quantity": 1}, {"description": "X-Ray Chest", "unit_price": "400.00"}]},
            format="json")
        self.assertEqual(r.status_code, 201, r.content)
        bill = r.json()
        self.assertEqual(bill["total"], "850.00")
        self.assertEqual(bc.post(f"/api/v1/billing/bills/{bill['id']}/payments/", {"amount": "100"},
                                 format="json").status_code, 400)  # draft
        bc.post(f"/api/v1/billing/bills/{bill['id']}/issue/")
        r = bc.post(f"/api/v1/billing/bills/{bill['id']}/payments/", {"amount": "350", "method": "CASH"}, format="json")
        self.assertEqual(r.json()["status"], "PARTIALLY_PAID")
        self.assertEqual(bc.post(f"/api/v1/billing/bills/{bill['id']}/payments/", {"amount": "500", "method": "UPI"},
                                 format="json").status_code, 400)  # UPI needs ref
        self.assertEqual(bc.post(f"/api/v1/billing/bills/{bill['id']}/payments/", {"amount": "9999"},
                                 format="json").status_code, 400)  # overpayment
        r = bc.post(f"/api/v1/billing/bills/{bill['id']}/payments/",
                    {"amount": "500", "method": "UPI", "reference": "UPI123"}, format="json")
        self.assertEqual(r.json()["status"], "PAID")
        self.assertEqual(r.json()["balance"], "0.00")
        s = bc.get("/api/v1/billing/summary/").json()
        self.assertEqual(s["collected"], "850.00")
        self.assertEqual(s["by_method"]["UPI"], "500.00")
        self.assertTrue(bc.get(f"/api/v1/billing/bills/{bill['id']}/pdf/").content.startswith(b"%PDF"))
        self.assertEqual(self.client_for(self.doctor_b).get(f"/api/v1/billing/bills/{bill['id']}/").status_code, 404)  # other tenant
