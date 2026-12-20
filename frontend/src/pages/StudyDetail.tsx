import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, openFile, uploadImages } from '../api'
import { useAuth } from '../auth'
import { Badge, Card, DynamicField, ErrorBox, fmtDate, useAsync } from '../components/ui'
import type { Field } from '../types'

export default function StudyDetail() {
  const { id } = useParams()
  const { can } = useAuth()
  const { data: study, error, reload, setData } = useAsync(() => api(`/radiology/studies/${id}/`), [id])
  if (error) return <ErrorBox error={error} />
  if (!study) return <div>Loading…</div>
  return (
    <>
      <h1>{study.accession_number} <span className="muted">{study.modality} {study.body_part} {study.description}</span></h1>
      <p><Link to={`/patients/${study.patient}`}>{study.patient_name}</Link> <span className="muted">{study.patient_mrn}</span> · <Badge value={study.status} /> · Study UID <code className="small">{study.study_instance_uid}</code></p>
      {study.clinical_indication && <p className="muted">Indication: {study.clinical_indication}</p>}
      {can('imaging_upload') && study.status !== 'CANCELLED' && <Uploader studyId={study.id} onDone={(s) => setData(s)} />}
      <Viewer study={study} />
      {can('report_author') ? <ReportEditor study={study} onChange={reload} /> : study.report_id && <ReleasedReport reportId={study.report_id} />}
    </>
  )
}

function Uploader({ studyId, onDone }: { studyId: number; onDone: (s: any) => void }) {
  const [files, setFiles] = useState<File[]>([])
  const [series, setSeries] = useState('')
  const [busy, setBusy] = useState(false)
  const [res, setRes] = useState<any>(null)
  const [err, setErr] = useState('')
  const [progress, setProgress] = useState('')
  return (
    <Card title="Upload images">
      <div className="drop" onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); setFiles([...e.dataTransfer.files]) }}>
        <p>Drop DICOM (.dcm), JPEG or PNG files here, or</p>
        <input type="file" multiple accept=".dcm,.dicom,.jpg,.jpeg,.png,application/dicom,image/jpeg,image/png" onChange={(e) => setFiles([...(e.target.files || [])])} />
        {files.length > 0 && <p>{files.length} file(s) selected</p>}
      </div>
      <label className="field"><span>Series description (for JPEG/PNG)</span><input value={series} onChange={(e) => setSeries(e.target.value)} placeholder="Uploaded images" /></label>
      <button disabled={!files.length || busy} onClick={async () => {
        setBusy(true); setErr(''); setRes(null)
        try {
          const r = await uploadImages(studyId, files, series, setProgress)
          setRes(r); if (r.study) onDone(r.study)
          if (r.accepted.length) setFiles([])
          else setErr('No files were accepted.')
        }
        catch (x: any) { setErr(x.message) }
        finally { setBusy(false); setProgress('') }
      }}>{busy ? 'Uploading…' : 'Upload & validate'}</button>
      {busy && progress && <p className="small muted">{progress}</p>}
      <ErrorBox error={err} />
      {res && <ul className="small">
        {res.accepted?.map((a: any) => <li key={a.instance_id} className="ok-text">✓ {a.filename} ({a.format}){a.warnings?.map((w: string) => <div key={w} className="warn-text">⚠ {w}</div>)}</li>)}
        {res.rejected?.map((r: any) => <li key={r.filename} className="err-text">✕ {r.filename}: {r.error}</li>)}
      </ul>}
    </Card>
  )
}

function Viewer({ study }: { study: any }) {
  const instances = study.series.flatMap((s: any) => s.instances.map((i: any) => ({ ...i, series: s })))
  const [sel, setSel] = useState<any>(instances[0] || null)
  const [b, setB] = useState(100)
  const [c, setC] = useState(100)
  const [inv, setInv] = useState(false)
  const [zoom, setZoom] = useState(1)
  useEffect(() => { if (!sel && instances[0]) setSel(instances[0]) }, [instances.length])
  if (!instances.length) return <Card title="Images"><p className="muted">No images uploaded yet.</p></Card>
  return (
    <Card title="Images" actions={<span className="muted small">Basic preview viewer. Full diagnostic viewing (OHIF) is planned.</span>}>
      <div className="viewer">
        <div className="thumbs">
          {study.series.map((s: any) => <div key={s.id}><div className="small muted">Series {s.series_number ?? ''} {s.modality} {s.description}</div>
            {s.instances.map((i: any) => <img key={i.id} className={sel?.id === i.id ? 'sel' : ''} src={i.has_preview ? `/api/v1/radiology/instances/${i.id}/preview/` : ''} alt={i.original_filename} onClick={() => setSel({ ...i, series: s })} />)}</div>)}
        </div>
        {sel && <div className="main-view">
          <div className="row small">
            <label>Brightness <input type="range" min={20} max={300} value={b} onChange={(e) => setB(+e.target.value)} /></label>
            <label>Contrast <input type="range" min={20} max={300} value={c} onChange={(e) => setC(+e.target.value)} /></label>
            <label>Zoom <input type="range" min={1} max={4} step={0.25} value={zoom} onChange={(e) => setZoom(+e.target.value)} /></label>
            <label><input type="checkbox" checked={inv} onChange={(e) => setInv(e.target.checked)} /> Invert</label>
            <button className="secondary" onClick={() => { setB(100); setC(100); setInv(false); setZoom(1) }}>Reset</button>
            <button className="secondary" onClick={() => openFile(`/radiology/instances/${sel.id}/file/`)}>Original file</button>
          </div>
          <div className="canvas">
            {sel.has_preview ? <img src={`/api/v1/radiology/instances/${sel.id}/preview/`} style={{ filter: `brightness(${b}%) contrast(${c}%) invert(${inv ? 1 : 0})`, transform: `scale(${zoom})` }} alt="" />
              : <p className="muted">No preview for this file (compressed DICOM). Download the original.</p>}
          </div>
          <div className="small muted">{sel.original_filename} · {sel.file_format} · {sel.columns}×{sel.rows} · {(sel.size_bytes / 1024).toFixed(0)} KB
            {sel.metadata?.Modality && <> · {Object.entries(sel.metadata).filter(([k]) => ['Modality', 'BodyPartExamined', 'StudyDate', 'Manufacturer', 'ViewPosition'].includes(k)).map(([k, v]) => `${k}: ${v}`).join(' · ')}</>}</div>
        </div>}
      </div>
    </Card>
  )
}

function ReleasedReport({ reportId }: { reportId: number }) {
  const { data: r, error } = useAsync(() => api(`/radiology/reports/${reportId}/`), [reportId])
  if (error) return <Card title="Report"><p className="muted">The report has not been released yet.</p></Card>
  if (!r) return null
  return (
    <Card title={`Report v${r.released_version_number}`} actions={<button className="secondary" onClick={() => openFile(`/radiology/reports/${r.id}/pdf/`)}>PDF</button>}>
      <h4>Findings</h4><p className="pre">{r.findings}</p><h4>Impression</h4><p className="pre"><b>{r.impression}</b></p>
      {r.recommendations && <><h4>Recommendations</h4><p className="pre">{r.recommendations}</p></>}
    </Card>
  )
}

function ReportEditor({ study, onChange }: { study: any; onChange: () => void }) {
  const { can } = useAuth()
  const { data: templates } = useAsync(() => api<any[]>('/radiology/templates/'))
  const [r, setR] = useState<any>(null)
  const [err, setErr] = useState('')
  const [msg, setMsg] = useState('')
  const [pwd, setPwd] = useState('')
  const [reason, setReason] = useState('')
  const [sug, setSug] = useState<any>(null)
  const [verKey, setVerKey] = useState(0)

  useEffect(() => { if (study.report_id) api(`/radiology/reports/${study.report_id}/`).then(setR) }, [study.report_id])

  const call = async (fn: () => Promise<any>, ok = '') => {
    setErr(''); setMsg('')
    try { const x = await fn(); if (x?.id && x.study) setR(x); if (ok) setMsg(ok); onChange(); setVerKey((k) => k + 1); return x } catch (e: any) { setErr(e.message) }
  }

  if (!r) return (
    <Card title="Report">
      {study.status === 'CANCELLED' ? <p className="muted">Study cancelled.</p> :
        <button onClick={() => call(() => api('/radiology/reports/', { body: { study: study.id } }))}>Start report</button>}
      <ErrorBox error={err} />
    </Card>
  )
  const editable = ['DRAFT', 'AMENDING'].includes(r.status)
  const tpl = templates?.find((t) => t.key === r.template)
  const set = (k: string) => (e: any) => setR({ ...r, [k]: e.target.value })
  const save = () => call(() => api(`/radiology/reports/${r.id}/`, { method: 'PATCH', body: {
    template: r.template, clinical_history: r.clinical_history, technique: r.technique, comparison: r.comparison,
    findings: r.findings, impression: r.impression, recommendations: r.recommendations, structured_fields: r.structured_fields } }), 'Draft saved.')

  return (
    <>
      <Card title={<>Report <Badge value={r.status} /> {r.current_version && <span className="muted small">signed v{r.current_version}{r.released_version_number ? `, released v${r.released_version_number}` : ''}</span>}</>}
        actions={r.current_version && <button className="secondary" onClick={() => openFile(`/radiology/reports/${r.id}/pdf/`)}>PDF (latest)</button>}>
        {r.status === 'AMENDING' && <div className="notice">Amendment in progress. Reason: {r.pending_amendment_reason}. Earlier signed versions stay unchanged.</div>}
        {r.has_unreleased_changes && r.status === 'SIGNED' && <div className="notice">A newer signed version is not yet released.</div>}
        <div className="form-grid">
          <label className="field"><span>Template</span><select disabled={!editable} value={r.template} onChange={set('template')}>{templates?.map((t) => <option key={t.key} value={t.key}>{t.label}</option>)}</select></label>
          <label className="field wide"><span>Clinical history</span><textarea rows={2} disabled={!editable} value={r.clinical_history} onChange={set('clinical_history')} /></label>
          <label className="field wide"><span>Technique</span><textarea rows={2} disabled={!editable} value={r.technique} onChange={set('technique')} /></label>
          <label className="field wide"><span>Comparison</span><input disabled={!editable} value={r.comparison} onChange={set('comparison')} /></label>
          {tpl?.fields.map((f: Field) => <DynamicField key={f.key} field={f} disabled={!editable} value={r.structured_fields?.[f.key]} onChange={(v) => setR({ ...r, structured_fields: { ...r.structured_fields, [f.key]: v } })} />)}
          <label className="field wide"><span>Findings *</span><textarea rows={6} disabled={!editable} value={r.findings} onChange={set('findings')} /></label>
          <label className="field wide"><span>Impression *</span><textarea rows={3} disabled={!editable} value={r.impression} onChange={set('impression')} /></label>
          <label className="field wide"><span>Recommendations</span><textarea rows={2} disabled={!editable} value={r.recommendations} onChange={set('recommendations')} /></label>
        </div>
        <ErrorBox error={err} />{msg && <div className="ok">{msg}</div>}
        {editable && <div className="row">
          <button onClick={save}>Save draft</button>
          <button className="secondary" onClick={async () => { await save(); const s = await call(() => api(`/radiology/reports/${r.id}/ai-suggest/`, { method: 'POST' })); if (s) setSug(s) }}>AI assist (suggest)</button>
          <input type="password" placeholder="Your password to sign" value={pwd} onChange={(e) => setPwd(e.target.value)} />
          <button disabled={!pwd} onClick={async () => { await save(); await call(() => api(`/radiology/reports/${r.id}/sign/`, { body: { password: pwd } }), 'Report signed.'); setPwd('') }}>Sign report</button>
          {r.status === 'AMENDING' && <button className="secondary" onClick={() => call(() => api(`/radiology/reports/${r.id}/discard-amendment/`, { method: 'POST' }))}>Discard amendment</button>}
        </div>}
        {r.status === 'SIGNED' && can('report_release') && <button onClick={() => call(() => api(`/radiology/reports/${r.id}/release/`, { method: 'POST' }), 'Report released.')}>Release report v{r.current_version}</button>}
        {['SIGNED', 'RELEASED'].includes(r.status) && <div className="row">
          <input placeholder="Reason for amendment" value={reason} onChange={(e) => setReason(e.target.value)} />
          <button className="secondary" disabled={reason.trim().length < 5} onClick={() => { call(() => api(`/radiology/reports/${r.id}/amend/`, { body: { reason } })); setReason('') }}>Amend report</button></div>}
      </Card>
      {sug && <Card title="AI suggestion: review before use" actions={<span className="muted small">{sug.provider}</span>}>
        <div className="notice">{sug.suggestion.note} Nothing is added to the report unless you apply it, and you still sign the report yourself.</div>
        {['technique', 'findings', 'impression'].map((k) => sug.suggestion[k] && <div key={k}><h4>{k}</h4><p className="pre">{sug.suggestion[k]}</p></div>)}
        {sug.suggestion.checklist?.length > 0 && <><h4>Checklist</h4><ul>{sug.suggestion.checklist.map((c: string) => <li key={c}>{c}</li>)}</ul></>}
        {sug.status === 'PENDING_REVIEW' && <div className="row">
          <button onClick={async () => { const x = await call(() => api(`/radiology/reports/${r.id}/ai-suggestions/${sug.id}/review/`, { body: { decision: 'apply', fields: ['technique', 'findings', 'impression'].filter((k) => sug.suggestion[k]) } })); if (x) { setR(x.report); setSug(null) } }}>Apply to draft</button>
          <button className="secondary" onClick={async () => { await call(() => api(`/radiology/reports/${r.id}/ai-suggestions/${sug.id}/review/`, { body: { decision: 'reject' } })); setSug(null) }}>Reject</button></div>}
      </Card>}
      <Versions key={`v${verKey}`} reportId={r.id} />
      {r.released_version_number && <DeliveryBox key={`d${verKey}`} reportId={r.id} />}
    </>
  )
}

function Versions({ reportId }: { reportId: number }) {
  const { data } = useAsync(() => api<any[]>(`/radiology/reports/${reportId}/versions/`), [reportId])
  if (!data?.length) return null
  return (
    <Card title="Version history">
      <table><thead><tr><th>Version</th><th>Signed by</th><th>Signed at</th><th>Type</th><th>Integrity</th><th></th></tr></thead>
        <tbody>{data.map((v) => <tr key={v.id}><td>v{v.version_number}</td><td>{v.signed_by_name}</td><td>{fmtDate(v.signed_at)}</td>
          <td>{v.is_amendment ? <>Amendment: {v.amendment_reason}</> : 'Original'}{v.ai_assisted && ' · AI-assisted'}</td>
          <td>{v.integrity_ok ? '✓ hash ok' : '✕ mismatch'}</td><td><button className="link" onClick={() => openFile(`/radiology/reports/${reportId}/pdf/?version=${v.version_number}`)}>PDF</button></td></tr>)}</tbody></table>
    </Card>
  )
}

export function DeliveryBox({ reportId }: { reportId: number }) {
  const { data, reload } = useAsync(() => api<any[]>(`/radiology/reports/${reportId}/deliveries/`), [reportId])
  const [f, setF] = useState({ method: 'PRINT', recipient: '' })
  const [err, setErr] = useState('')
  return (
    <Card title="Delivery">
      <table><thead><tr><th>When</th><th>Version</th><th>Method</th><th>Recipient</th><th>Status</th><th></th></tr></thead>
        <tbody>{data?.map((d) => <tr key={d.id}><td>{fmtDate(d.created_at)}</td><td>v{d.version_number}{!d.is_current && <span className="warn-text"> (superseded)</span>}</td><td>{d.method}</td><td>{d.recipient}</td><td><Badge value={d.status} /></td>
          <td>{['PENDING', 'SENT'].includes(d.status) && <div className="row">{['SENT', 'DELIVERED', 'FAILED'].filter((s) => s !== d.status).map((s) => <button key={s} className="link" onClick={async () => { await api(`/radiology/deliveries/${d.id}/`, { method: 'PATCH', body: { status: s } }); reload() }}>{s.toLowerCase()}</button>)}</div>}</td></tr>)}</tbody></table>
      <div className="row">
        <select value={f.method} onChange={(e) => setF({ ...f, method: e.target.value })}>{['PRINT', 'EMAIL', 'WHATSAPP', 'REFERRING_DOCTOR', 'PORTAL'].map((m) => <option key={m}>{m}</option>)}</select>
        <input placeholder="Recipient (name / email / phone)" value={f.recipient} onChange={(e) => setF({ ...f, recipient: e.target.value })} />
        <button onClick={async () => { setErr(''); try { await api(`/radiology/reports/${reportId}/deliveries/`, { body: f }); setF({ ...f, recipient: '' }); reload() } catch (x: any) { setErr(x.message) } }}>Record delivery</button>
      </div>
      <ErrorBox error={err} />
    </Card>
  )
}

