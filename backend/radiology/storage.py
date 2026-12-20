"""
Private image storage. Files live outside any publicly served directory and
are only streamed by authenticated, tenant-scoped views (FR-RAD-06, NFR 7.2).

The demo deploy uses local disk (ephemeral on Render free tier). To move to
durable object storage, set RADIOLOGY_STORAGE_BACKEND to a Django storage
class (e.g. storages.backends.s3.S3Storage) with private ACLs.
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
