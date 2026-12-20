"""
Private image storage. Files live outside any publicly served directory and
are only streamed by authenticated, tenant-scoped views (FR-RAD-06, NFR 7.2).

Local development uses disk under PRIVATE_MEDIA_ROOT. On Vercel the default is
a private Vercel Blob store (radiology.blob_storage.VercelBlobStorage). Any other
Django storage class can be set with RADIOLOGY_STORAGE_BACKEND.
"""
from functools import lru_cache

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.utils.module_loading import import_string


@lru_cache(maxsize=1)
def image_storage():
    backend = getattr(settings, "RADIOLOGY_STORAGE_BACKEND", None)
    if backend:
        return import_string(backend)()
    # base_url=None: this storage has no public URL by design.
    return FileSystemStorage(location=str(settings.PRIVATE_MEDIA_ROOT), base_url=None)
