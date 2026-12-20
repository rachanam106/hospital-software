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
