import { useEffect, useState, type ReactNode } from 'react'
import type { Field } from '../types'

export function useAsync<T>(fn: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string>('')
  const [loading, setLoading] = useState(true)
  const [tick, setTick] = useState(0)
  useEffect(() => {
    let live = true
    setLoading(true)
    fn()
      .then((d) => live && (setData(d), setError('')))
      .catch((e) => live && setError(e.message || String(e)))
      .finally(() => live && setLoading(false))
    return () => {
      live = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick])
  return { data, error, loading, reload: () => setTick((t) => t + 1), setData }
}

export function Card({ title, children, actions }: { title?: ReactNode; children: ReactNode; actions?: ReactNode }) {
  return (
    <section className="card">
      {(title || actions) && (
        <div className="card-head">
          <h3>{title}</h3>
          <div className="row">{actions}</div>
        </div>
      )}
      {children}
    </section>
  )
}

export function ErrorBox({ error }: { error?: string }) {
  return error ? <div className="error" role="alert">{error}</div> : null
}

export function Badge({ value }: { value: string }) {
  return <span className={`badge b-${value.toLowerCase()}`}>{value.replace(/_/g, ' ')}</span>
}

export function Stat({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="stat">
      <div className="stat-v">{value}</div>
      <div className="stat-l">{label}</div>
    </div>
  )
}

/** Renders a config-driven field (specialty consultation fields, report template fields). */
export function DynamicField({ field, value, onChange, disabled }: {
  field: Field; value: unknown; onChange: (v: unknown) => void; disabled?: boolean
}) {
  const v = (value ?? '') as string
  let input: ReactNode
  if (field.type === 'text')
    input = <textarea rows={2} value={v} disabled={disabled} onChange={(e) => onChange(e.target.value)} />
  else if (field.type === 'choice')
    input = (
      <select value={v} disabled={disabled} onChange={(e) => onChange(e.target.value)}>
        <option value="">-</option>
        {field.options?.map((o) => <option key={o}>{o}</option>)}
      </select>
    )
  else
    input = (
      <input
        type={field.type === 'number' ? 'number' : field.type === 'date' ? 'date' : 'text'}
        value={v}
        disabled={disabled}
        onChange={(e) => onChange(field.type === 'number' && e.target.value !== '' ? Number(e.target.value) : e.target.value)}
      />
    )
  return (
    <label className="field">
      <span>{field.label}</span>
      {input}
    </label>
  )
}

export const fmtDate = (s?: string | null) => (s ? new Date(s).toLocaleString() : '-')
export const fmtDay = (s?: string | null) => (s ? new Date(s).toLocaleDateString() : '-')
