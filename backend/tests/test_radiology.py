import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from radiology.models import ReportVersion
from radiology.storage import image_storage

from .helpers import PWD, BaseAPITest, make_dicom, make_jpeg, make_png


class RadiologyTests(BaseAPITest):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.ovr = override_settings(PRIVATE_MEDIA_ROOT=self.tmp)
        self.ovr.enable()
        image_storage.cache_clear()
        self.rc = self.client_for(self.radiologist)
        self.dc = self.client_for(self.doctor)
        self.patient = self.mk_patient()

    def tearDown(self):
        self.ovr.disable()
        image_storage.cache_clear()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _study(self, **kw):
        inv = self.dc.post("/api/v1/investigations/", {"patient": self.patient["id"], "category": "IMAGING",
                                                       "test_name": "X-Ray Chest", "modality": "CR",
                                                       "body_part": "Chest"}, format="json").json()
        r = self.rc.post("/api/v1/radiology/studies/", {"patient": self.patient["id"], "investigation": inv["id"], **kw},
                         format="json")
        self.assertEqual(r.status_code, 201, r.content)
        return r.json(), inv

    def _upload(self, study_id, *files):
        return self.rc.post(f"/api/v1/radiology/studies/{study_id}/upload/",
                            {"files": [SimpleUploadedFile(n, d) for n, d in files]}, format="multipart")

    def test_upload_validation_and_private_retrieval(self):
        study, inv = self._study()
        self.assertEqual(study["modality"], "CR")  # inherited from investigation
        d1 = make_dicom(patient_id=self.patient["mrn"])
        r = self._upload(study["id"], ("a.dcm", d1), ("b.png", make_png()), ("c.jpg", make_jpeg()),
                         ("evil.dcm", b"not a dicom" * 20), ("fake.png", make_jpeg()), ("x.txt", b"hello"))
        self.assertEqual(r.status_code, 201, r.content)
        body = r.json()
        self.assertEqual(len(body["accepted"]), 3, body)
        self.assertEqual({x["filename"] for x in body["rejected"]}, {"evil.dcm", "fake.png", "x.txt"})
        self.assertEqual(body["study"]["status"], "ACQUIRED")
        self.assertEqual(len(body["study"]["series"]), 2)  # DICOM series + uploaded images series
        # duplicate DICOM instance is rejected
        r = self._upload(study["id"], ("a.dcm", d1))
        self.assertEqual(r.status_code, 400)
        # mismatching StudyInstanceUID is rejected
        r = self._upload(study["id"], ("other.dcm", make_dicom()))
        self.assertIn("does not match", r.json()["rejected"][0]["error"])
        dicom_inst = next(x for x in body["accepted"] if x["format"] == "DICOM")["instance_id"]
        prev = self.dc.get(f"/api/v1/radiology/instances/{dicom_inst}/preview/")
        self.assertEqual(prev.status_code, 200)
        self.assertEqual(prev["Content-Type"], "image/png")
        self.assertTrue(b"".join(prev.streaming_content).startswith(b"\x89PNG"))
        f = self.dc.get(f"/api/v1/radiology/instances/{dicom_inst}/file/")
        self.assertEqual(f["Content-Type"], "application/dicom")
        # receptionist and other tenant cannot fetch images
        self.assertEqual(self.client_for(self.reception).get(
            f"/api/v1/radiology/instances/{dicom_inst}/file/").status_code, 403)
        self.assertEqual(self.client_for(self.doctor_b).get(
            f"/api/v1/radiology/instances/{dicom_inst}/file/").status_code, 404)
        self.assertEqual(self.dc.get(f"/api/v1/investigations/{inv['id']}/").json()["status"], "IN_PROGRESS")

    def test_dicom_patient_mismatch_warns(self):
        study, _ = self._study()
        r = self._upload(study["id"], ("a.dcm", make_dicom(patient_id="SOMEONE-ELSE")))
        self.assertEqual(r.status_code, 201)
        self.assertTrue(any("differs from MRN" in w for w in r.json()["accepted"][0]["warnings"]))

    def test_report_lifecycle_sign_release_amend(self):
        study, inv = self._study()
        self._upload(study["id"], ("a.dcm", make_dicom(patient_id=self.patient["mrn"])))
        r = self.rc.post("/api/v1/radiology/reports/", {"study": study["id"]}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        rep = r.json()
        self.assertEqual(rep["template"], "xr_chest")  # chosen from modality + body part
        rid = rep["id"]
        # only reporting staff can create reports; doctors can't see drafts
        self.assertEqual(self.dc.post("/api/v1/radiology/reports/", {"study": study["id"]}, format="json").status_code, 403)
        self.assertEqual(self.dc.get(f"/api/v1/radiology/reports/{rid}/").status_code, 404)
        self.rc.patch(f"/api/v1/radiology/reports/{rid}/", {"findings": "Clear lungs.", "impression": "Normal.",
                                                            "structured_fields": {"lungs": "Clear"}}, format="json")
        # AI suggestion must be explicitly applied
        sug = self.rc.post(f"/api/v1/radiology/reports/{rid}/ai-suggest/").json()
        self.assertEqual(sug["status"], "PENDING_REVIEW")
        self.assertEqual(self.rc.get(f"/api/v1/radiology/reports/{rid}/").json()["findings"], "Clear lungs.")
        r = self.rc.post(f"/api/v1/radiology/reports/{rid}/ai-suggestions/{sug['id']}/review/",
                         {"decision": "apply", "fields": ["technique"]}, format="json")
        self.assertTrue(r.json()["report"]["ai_assisted"])
        # signing needs password
        self.assertEqual(self.rc.post(f"/api/v1/radiology/reports/{rid}/sign/", {"password": "bad"},
                                      format="json").status_code, 400)
        r = self.rc.post(f"/api/v1/radiology/reports/{rid}/sign/", {"password": PWD}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["status"], "SIGNED")
        self.assertEqual(r.json()["current_version"], 1)
        # signed reports are locked
        self.assertEqual(self.rc.patch(f"/api/v1/radiology/reports/{rid}/", {"findings": "x"}, format="json").status_code, 400)
        # cannot deliver before release
        self.assertEqual(self.rc.post(f"/api/v1/radiology/reports/{rid}/deliveries/", {"method": "PRINT"},
                                      format="json").status_code, 400)
        r = self.rc.post(f"/api/v1/radiology/reports/{rid}/release/")
        self.assertEqual(r.json()["status"], "RELEASED")
        self.assertEqual(self.dc.get(f"/api/v1/investigations/{inv['id']}/").json()["status"], "COMPLETED")
        # doctor now sees the released content
        self.assertEqual(self.dc.get(f"/api/v1/radiology/reports/{rid}/").json()["impression"], "Normal.")
        d = self.rc.post(f"/api/v1/radiology/reports/{rid}/deliveries/", {"method": "EMAIL", "recipient": "ref@example.com"},
                         format="json")
        self.assertEqual(d.status_code, 201)
        ac = self.client_for(self.admin)
        r = ac.patch(f"/api/v1/radiology/deliveries/{d.json()['id']}/", {"status": "DELIVERED"}, format="json")
        self.assertEqual(r.json()["status"], "DELIVERED")
        self.assertEqual(ac.get(f"/api/v1/radiology/reports/{rid}/").status_code, 403)  # admin: no clinical content

        # amendment keeps v1 intact
        self.assertEqual(self.rc.post(f"/api/v1/radiology/reports/{rid}/amend/", {"reason": ""}, format="json").status_code, 400)
        self.rc.post(f"/api/v1/radiology/reports/{rid}/amend/", {"reason": "Missed rib fracture"}, format="json")
        self.assertEqual(self.rc.post(f"/api/v1/radiology/reports/{rid}/sign/", {"password": PWD},
                                      format="json").status_code, 400)  # no changes
        self.rc.patch(f"/api/v1/radiology/reports/{rid}/", {"impression": "Undisplaced left 6th rib fracture."}, format="json")
        # doctor still sees released v1 while amendment is drafted
        self.assertEqual(self.dc.get(f"/api/v1/radiology/reports/{rid}/").json()["impression"], "Normal.")
        r = self.rc.post(f"/api/v1/radiology/reports/{rid}/sign/", {"password": PWD}, format="json")
        self.assertEqual(r.json()["current_version"], 2)
        self.assertTrue(r.json()["has_unreleased_changes"])
        self.rc.post(f"/api/v1/radiology/reports/{rid}/release/")
        vers = self.rc.get(f"/api/v1/radiology/reports/{rid}/versions/").json()
        self.assertEqual([v["version_number"] for v in vers], [1, 2])
        self.assertEqual(vers[0]["content"]["impression"], "Normal.")
        self.assertTrue(vers[1]["is_amendment"])
        self.assertEqual(vers[1]["amendment_reason"], "Missed rib fracture")
        self.assertTrue(all(v["integrity_ok"] for v in vers))
        # old delivery is flagged as not current
        dl = self.rc.get(f"/api/v1/radiology/reports/{rid}/deliveries/").json()
        self.assertFalse(dl[0]["is_current"])
        # PDF of each version
        for n in (1, 2):
            pdf = self.dc.get(f"/api/v1/radiology/reports/{rid}/pdf/?version={n}")
            self.assertTrue(pdf.content.startswith(b"%PDF"), n)
        # versions are immutable at the model level
        v1 = ReportVersion.objects.get(report_id=rid, version_number=1)
        with self.assertRaises(ValueError):
            v1.save()
        with self.assertRaises(ValueError):
            v1.delete()

    def test_template_suggestion_for_chest(self):
        r = self.rc.post("/api/v1/radiology/studies/", {"patient": self.patient["id"], "modality": "CR",
                                                        "body_part": "Chest"}, format="json").json()
        rep = self.rc.post("/api/v1/radiology/reports/", {"study": r["id"]}, format="json").json()
        self.assertEqual(rep["template"], "xr_chest")
        self.assertIn("No acute cardiopulmonary", rep["impression"])
