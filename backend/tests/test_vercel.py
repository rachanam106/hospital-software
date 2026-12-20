"""Chunked image upload (for Vercel's request size cap) and the Vercel Blob storage backend."""
import contextlib
import os
import shutil
import tempfile
import types
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from radiology import blob_storage
from radiology.storage import image_storage

from .helpers import BaseAPITest, make_dicom


class FakeBlobSDK:
    """In-memory stand-in for `vercel.blob.sync`, private store."""

    class BlobNotFoundError(FileNotFoundError):
        pass

    def __init__(self):
        self.blobs = {}

    def put_blob(self, pathname, body, *, access, allow_overwrite=False, **kw):
        assert access == "private"
        if pathname in self.blobs and not allow_overwrite:
            raise RuntimeError("exists")
        self.blobs[pathname] = bytes(body)
        return types.SimpleNamespace(pathname=pathname, url=f"https://x.private.blob.vercel-storage.com/{pathname}")

    def _get(self, name):
        if name not in self.blobs:
            raise self.BlobNotFoundError(name)
        return self.blobs[name]

    def get_blob(self, name, *, access):
        return types.SimpleNamespace(body=self._get(name))

    @contextlib.contextmanager
    def stream_blob(self, name, *, access):
        yield _Download(self._get(name))

    def head_blob(self, name):
        return types.SimpleNamespace(size=len(self._get(name)))

    def delete_blob(self, name):
        self.blobs.pop(name, None)


class _Download:
    def __init__(self, data):
        self.metadata = types.SimpleNamespace(size=len(data))
        self._chunks = [data[i:i + 7] for i in range(0, len(data), 7)]

    def __iter__(self):
        return iter(self._chunks)


class ChunkedUploadTests(BaseAPITest):
    storage_backend = ""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.ovr = override_settings(PRIVATE_MEDIA_ROOT=self.tmp, RADIOLOGY_STORAGE_BACKEND=self.storage_backend)
        self.ovr.enable()
        image_storage.cache_clear()
        self.chunk = mock.patch("radiology.views.UPLOAD_CHUNK_BYTES", 300)
        self.chunk.start()
        self.rc = self.client_for(self.radiologist)
        self.dc = self.client_for(self.doctor)
        self.patient = self.mk_patient()
        r = self.rc.post("/api/v1/radiology/studies/", {"patient": self.patient["id"], "modality": "CR"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.study = r.json()["id"]
        self.base = f"/api/v1/radiology/studies/{self.study}"

    def tearDown(self):
        self.chunk.stop()
        self.ovr.disable()
        image_storage.cache_clear()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _start(self, client, name, size):
        return client.post(f"{self.base}/upload-start/", {"filename": name, "size": size}, format="json")

    def _send(self, uid, data, size=300):
        for i in range(0, len(data), size):
            r = self.rc.post(f"{self.base}/upload-chunk/", {
                "upload_id": uid, "index": i // size, "chunk": SimpleUploadedFile("c.part", data[i:i + size])},
                format="multipart")
            self.assertEqual(r.status_code, 200, r.content)

    def test_chunked_dicom_upload_round_trip(self):
        data = make_dicom(patient_id=self.patient["mrn"])
        self.assertGreater(len(data), 600)  # several chunks
        r = self._start(self.rc, "big.dcm", len(data))
        self.assertEqual(r.status_code, 201, r.content)
        start = r.json()
        self.assertEqual(start["parts"], -(-len(data) // 300))
        self._send(start["upload_id"], data)
        r = self.rc.post(f"{self.base}/upload-complete/", {"upload_id": start["upload_id"]}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        body = r.json()
        self.assertEqual([a["format"] for a in body["accepted"]], ["DICOM"])
        self.assertEqual(body["study"]["status"], "ACQUIRED")
        inst = body["accepted"][0]["instance_id"]
        f = self.dc.get(f"/api/v1/radiology/instances/{inst}/file/")
        self.assertEqual(f.status_code, 200)
        self.assertEqual(b"".join(f.streaming_content), data)
        prev = self.dc.get(f"/api/v1/radiology/instances/{inst}/preview/")
        self.assertTrue(b"".join(prev.streaming_content).startswith(b"\x89PNG"))
        # temporary parts are cleaned up
        self.assertEqual(self._leftover_parts(), [])
        # completing twice fails cleanly (parts are gone)
        r = self.rc.post(f"{self.base}/upload-complete/", {"upload_id": start["upload_id"]}, format="json")
        self.assertEqual(r.status_code, 400)

    def _leftover_parts(self):
        root = os.path.join(self.tmp, "tmp_uploads")
        return [f for _, _, fs in os.walk(root) for f in fs]

    def test_invalid_file_is_rejected_after_assembly(self):
        data = b"not a dicom" * 100
        start = self._start(self.rc, "evil.dcm", len(data)).json()
        self._send(start["upload_id"], data)
        r = self.rc.post(f"{self.base}/upload-complete/", {"upload_id": start["upload_id"]}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["rejected"][0]["filename"], "evil.dcm")

    def test_chunk_checks(self):
        data = make_dicom()
        start = self._start(self.rc, "a.dcm", len(data)).json()
        uid = start["upload_id"]
        # wrong chunk size
        r = self.rc.post(f"{self.base}/upload-chunk/", {"upload_id": uid, "index": 0,
                                                        "chunk": SimpleUploadedFile("c", b"x" * 10)}, format="multipart")
        self.assertEqual(r.status_code, 400)
        # out of range index
        r = self.rc.post(f"{self.base}/upload-chunk/", {"upload_id": uid, "index": 999,
                                                        "chunk": SimpleUploadedFile("c", b"x")}, format="multipart")
        self.assertEqual(r.status_code, 400)
        # tampered token
        r = self.rc.post(f"{self.base}/upload-complete/", {"upload_id": uid + "x"}, format="json")
        self.assertEqual(r.status_code, 400)
        # token for this study can't be used on another study
        other = self.rc.post("/api/v1/radiology/studies/", {"patient": self.patient["id"]}, format="json").json()
        r = self.rc.post(f"/api/v1/radiology/studies/{other['id']}/upload-complete/", {"upload_id": uid}, format="json")
        self.assertEqual(r.status_code, 400)
        # incomplete upload
        r = self.rc.post(f"{self.base}/upload-complete/", {"upload_id": uid}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_size_limit_and_permissions(self):
        with override_settings(MAX_UPLOAD_MB=1):
            self.assertEqual(self._start(self.rc, "a.dcm", 2 * 1024 * 1024).status_code, 400)
        self.assertEqual(self._start(self.rc, "a.dcm", 0).status_code, 400)
        self.assertEqual(self._start(self.client_for(self.reception), "a.dcm", 10).status_code, 403)
        self.assertEqual(self._start(self.client_for(self.doctor_b), "a.dcm", 10).status_code, 404)


class VercelBlobStorageTests(ChunkedUploadTests):
    """Same flows, with images kept in a (fake) private Vercel Blob store."""

    storage_backend = "radiology.blob_storage.VercelBlobStorage"

    def setUp(self):
        self.sdk = FakeBlobSDK()
        self.sdk_patch = mock.patch.object(blob_storage, "_sdk", return_value=self.sdk)
        self.sdk_patch.start()
        super().setUp()

    def tearDown(self):
        super().tearDown()
        self.sdk_patch.stop()

    def _leftover_parts(self):
        return [k for k in self.sdk.blobs if k.startswith("tmp_uploads/")]

    def test_images_live_in_blob_not_on_disk(self):
        self.test_chunked_dicom_upload_round_trip()
        names = list(self.sdk.blobs)
        self.assertTrue(names and all(n.startswith("clinic_") for n in names), names)
        self.assertEqual([f for _, _, fs in os.walk(self.tmp) for f in fs], [])
