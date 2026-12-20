"""
Django storage backend for a PRIVATE Vercel Blob store.

Used for medical images when the app runs on Vercel, where functions have no
persistent disk. Files are never given a public URL: a private Blob URL is not
readable without credentials, and the app streams images only through its
authenticated, tenant-scoped views (FR-RAD-06).

Credentials come from the environment, resolved by the `vercel-blob` SDK:
on Vercel, connecting the Blob store to the project sets BLOB_STORE_ID and an
OIDC token; elsewhere set BLOB_READ_WRITE_TOKEN.
"""
from django.core.files.base import File
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible


def _sdk():
    # Imported lazily so local development and tests don't need the package.
    from vercel.blob import sync as blob

    return blob


class _BlobFile(File):
    """Read-only file that streams a blob in chunks instead of loading it whole."""

    def __init__(self, name, ctx, download):
        self._ctx = ctx
        self._download = download
        self._iter = iter(download)
        self._buf = b""
        super().__init__(None, name)
        self.mode = "rb"

    @property
    def size(self):
        return self._download.metadata.size

    def read(self, n=-1):
        if n is None or n < 0:
            chunks = [self._buf] + list(self._iter)
            self._buf = b""
            return b"".join(chunks)
        while len(self._buf) < n:
            try:
                self._buf += next(self._iter)
            except StopIteration:
                break
        out, self._buf = self._buf[:n], self._buf[n:]
        return out

    def chunks(self, chunk_size=None):
        if self._buf:
            yield self._buf
            self._buf = b""
        yield from self._iter

    def __iter__(self):
        return self.chunks()

    def close(self):
        if self._ctx is not None:
            self._ctx.__exit__(None, None, None)
            self._ctx = None

    @property
    def closed(self):
        return self._ctx is None


@deconstructible
class VercelBlobStorage(Storage):
    access = "private"

    def _save(self, name, content):
        if hasattr(content, "seek"):
            content.seek(0)
        data = content.read()
        result = _sdk().put_blob(name, data, access=self.access, content_length=len(data),
                                 add_random_suffix=False, allow_overwrite=False,
                                 content_type="application/octet-stream")
        return result.pathname

    def _open(self, name, mode="rb"):
        if "w" in mode or "a" in mode:
            raise ValueError("VercelBlobStorage files are read-only; use save().")
        blob = _sdk()
        ctx = blob.stream_blob(name, access=self.access)
        try:
            download = ctx.__enter__()
        except blob.BlobNotFoundError as e:
            raise FileNotFoundError(name) from e
        return _BlobFile(name, ctx, download)

    def read_bytes(self, name) -> bytes:
        return _sdk().get_blob(name, access=self.access).body

    def exists(self, name):
        blob = _sdk()
        try:
            blob.head_blob(name)
            return True
        except blob.BlobNotFoundError:
            return False

    def delete(self, name):
        if name:
            _sdk().delete_blob(name)

    def size(self, name):
        return _sdk().head_blob(name).size

    def url(self, name):
        raise NotImplementedError("Private images have no public URL.")

    def get_available_name(self, name, max_length=None):
        # Callers always use unique (uuid) names; skip the extra HEAD round trip.
        return name


def read_all(storage, name) -> bytes:
    """Read a whole stored file, using the fast path when the backend has one."""
    if hasattr(storage, "read_bytes"):
        return storage.read_bytes(name)
    with storage.open(name, "rb") as f:
        return f.read()
