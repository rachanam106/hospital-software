// Thin fetch wrapper: same-origin, session cookie, CSRF header on writes.

export class ApiError extends Error {
  status: number
  data: unknown
  constructor(status: number, data: unknown) {
    super(formatError(data) || `Request failed (${status})`)
    this.status = status
    this.data = data
  }
}

function formatError(data: unknown): string {
  if (!data) return ''
  if (typeof data === 'string') return data
  if (Array.isArray(data)) return data.map(formatError).join(' ')
  if (typeof data === 'object') {
    const d = data as Record<string, unknown>
    if (typeof d.detail === 'string') return d.detail
    return Object.entries(d)
      .map(([k, v]) => (k === 'non_field_errors' ? formatError(v) : `${k}: ${formatError(v)}`))
      .join(' ')
  }
  return String(data)
}

function getCookie(name: string): string | null {
  const m = document.cookie.match(new RegExp('(^|;\\s*)' + name + '=([^;]*)'))
  return m ? decodeURIComponent(m[2]) : null
}

export async function ensureCsrf() {
  if (!getCookie('csrftoken')) await fetch('/api/v1/auth/csrf/', { credentials: 'same-origin' })
}

export async function api<T = any>(path: string, opts: { method?: string; body?: unknown; form?: FormData } = {}): Promise<T> {
  const method = opts.method || (opts.body || opts.form ? 'POST' : 'GET')
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (method !== 'GET') {
    await ensureCsrf()
    headers['X-CSRFToken'] = getCookie('csrftoken') || ''
  }
  let body: BodyInit | undefined
  if (opts.form) body = opts.form
  else if (opts.body !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(opts.body)
  }
  const res = await fetch(`/api/v1${path}`, { method, headers, body, credentials: 'same-origin' })
  if (res.status === 204) return undefined as T
  const ct = res.headers.get('content-type') || ''
  const data = ct.includes('application/json') ? await res.json() : await res.text()
  if (!res.ok) throw new ApiError(res.status, data)
  return data as T
}

export type Page<T> = { count: number; next: string | null; previous: string | null; results: T[] }

export async function list<T = any>(path: string): Promise<T[]> {
  const d = await api<Page<T> | T[]>(path)
  return Array.isArray(d) ? d : d.results
}

/** Open a protected file (PDF/image) in a new tab via a blob URL. */
export async function openFile(path: string) {
  const res = await fetch(`/api/v1${path}`, { credentials: 'same-origin' })
  if (!res.ok) throw new ApiError(res.status, await res.text())
  const url = URL.createObjectURL(await res.blob())
  window.open(url, '_blank', 'noopener')
  setTimeout(() => URL.revokeObjectURL(url), 60_000)
}

// --- Image upload --------------------------------------------------------
// Vercel caps a request body at about 4.5 MB. Small files go to /upload/ in
// batches that stay under that cap; larger files are sent in chunks through
// upload-start / upload-chunk / upload-complete and assembled on the server.

const BATCH_BYTES = 3 * 1024 * 1024
const MAX_BATCH_FILES = 50

export type UploadResult = {
  accepted: { filename: string; instance_id: number; format: string; warnings?: string[] }[]
  rejected: { filename: string; error: string }[]
  study: any
}

async function collect(into: UploadResult, call: () => Promise<UploadResult>) {
  try {
    const r = await call()
    into.accepted.push(...r.accepted); into.rejected.push(...r.rejected); into.study = r.study
  } catch (x) {
    const d = (x as ApiError).data as Partial<UploadResult> | undefined
    if (d?.rejected) { into.rejected.push(...d.rejected); if (d.study) into.study = d.study }
    else throw x
  }
}

async function uploadLarge(studyId: number, file: File, series: string, onProgress?: (msg: string) => void) {
  const base = `/radiology/studies/${studyId}`
  const start = await api<{ upload_id: string; chunk_size: number; parts: number }>(`${base}/upload-start/`, {
    body: { filename: file.name, size: file.size },
  })
  for (let i = 0; i < start.parts; i++) {
    onProgress?.(`${file.name}: part ${i + 1} of ${start.parts}`)
    const fd = new FormData()
    fd.append('upload_id', start.upload_id)
    fd.append('index', String(i))
    fd.append('chunk', file.slice(i * start.chunk_size, (i + 1) * start.chunk_size), `${file.name}.part`)
    let tries = 0
    for (;;) {
      try { await api(`${base}/upload-chunk/`, { form: fd }); break }
      catch (x) { if (++tries >= 3 || (x as ApiError).status < 500) throw x }
    }
  }
  onProgress?.(`${file.name}: validating`)
  return api<UploadResult>(`${base}/upload-complete/`, { body: { upload_id: start.upload_id, series_description: series } })
}

export async function uploadImages(studyId: number, files: File[], series: string, onProgress?: (msg: string) => void) {
  const out: UploadResult = { accepted: [], rejected: [], study: null }
  const small = files.filter((f) => f.size <= BATCH_BYTES)
  const large = files.filter((f) => f.size > BATCH_BYTES)
  let batch: File[] = []
  let bytes = 0
  const flush = async () => {
    if (!batch.length) return
    const fd = new FormData()
    batch.forEach((f) => fd.append('files', f))
    if (series) fd.append('series_description', series)
    onProgress?.(`Uploading ${batch.length} file(s)`)
    await collect(out, () => api<UploadResult>(`/radiology/studies/${studyId}/upload/`, { form: fd }))
    batch = []; bytes = 0
  }
  for (const f of small) {
    if (batch.length && (bytes + f.size > BATCH_BYTES || batch.length >= MAX_BATCH_FILES)) await flush()
    batch.push(f); bytes += f.size
  }
  await flush()
  for (const f of large) {
    try { await collect(out, () => uploadLarge(studyId, f, series, onProgress)) }
    catch (x) { out.rejected.push({ filename: f.name, error: (x as Error).message }) }
  }
  return out
}
