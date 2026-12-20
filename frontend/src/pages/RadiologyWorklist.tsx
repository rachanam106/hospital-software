import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, list } from '../api'
import { useAuth } from '../auth'
import { Badge, Card, ErrorBox, fmtDate, useAsync } from '../components/ui'
import type { Patient } from '../types'

const FILTERS: [string, string][] = [['ORDERED,ACQUIRED,IN_REPORTING', 'To do'], ['SIGNED', 'Awaiting release'], ['RELEASED', 'Released'], ['', 'All']]

export default function RadiologyWorklist() {
  const { can } = useAuth()
  const nav = useNavigate()
  const [status, setStatus] = useState(FILTERS[0][0])
  const [q, setQ] = useState('')
  const [err, setErr] = useState('')
  const { data, error } = useAsync(() => list(`/radiology/studies/?status=${status}&search=${encodeURIComponent(q)}`), [status, q])
  const { data: pending, reload: reloadPending } = useAsync(
    () => (can('clinical') && can('imaging_upload') ? list('/investigations/?category=IMAGING&status=REQUESTED') : Promise.resolve([])), [])

  const createFromInv = async (inv: any) => {
    setErr('')
    try { const s = await api('/radiology/studies/', { body: { patient: inv.patient, investigation: inv.id, referring_physician: inv.requested_by_name } }); reloadPending(); nav(`/radiology/studies/${s.id}`) }
    catch (x: any) { setErr(x.message) }
  }
  return (
    <>
      <h1>Radiology worklist</h1>
      <ErrorBox error={err} />
      {!!pending?.length && <Card title="Imaging requests waiting for a study">
        <table><thead><tr><th>Requested</th><th>Patient</th><th>Test</th><th>Priority</th><th></th></tr></thead>
          <tbody>{pending.map((i: any) => <tr key={i.id}><td>{fmtDate(i.created_at)}</td><td>{i.patient_name} <span className="muted">{i.patient_mrn}</span></td><td>{i.test_name} {i.modality} {i.body_part}</td><td><Badge value={i.priority} /></td><td><button onClick={() => createFromInv(i)}>Create study</button></td></tr>)}</tbody></table>
      </Card>}
      {can('imaging_upload') && <NewStudy onCreated={(id) => nav(`/radiology/studies/${id}`)} />}
      <Card title="Studies" actions={<><input placeholder="Accession, MRN or name" value={q} onChange={(e) => setQ(e.target.value)} />
        <div className="tabs">{FILTERS.map(([v, l]) => <button key={l} className={status === v ? '' : 'secondary'} onClick={() => setStatus(v)}>{l}</button>)}</div></>}>
        <ErrorBox error={error} />
        <table><thead><tr><th>Accession</th><th>Patient</th><th>Study</th><th>Images</th><th>Status</th><th>Report</th><th>Created</th></tr></thead>
          <tbody>{data?.map((s: any) => <tr key={s.id}><td><Link to={`/radiology/studies/${s.id}`}>{s.accession_number}</Link></td><td>{s.patient_name} <span className="muted">{s.patient_mrn}</span></td>
            <td>{s.modality} {s.body_part} {s.description}</td><td>{s.instance_count}</td><td><Badge value={s.status} /></td><td>{s.report_status ? <Badge value={s.report_status} /> : '-'}</td><td>{fmtDate(s.created_at)}</td></tr>)}
            {data?.length === 0 && <tr><td colSpan={7} className="muted">No studies.</td></tr>}</tbody></table>
      </Card>
    </>
  )
}

function NewStudy({ onCreated }: { onCreated: (id: number) => void }) {
  const [open, setOpen] = useState(false)
  const [q, setQ] = useState('')
  const [patient, setPatient] = useState<Patient | null>(null)
  const [f, setF] = useState({ modality: 'CR', body_part: '', description: '', referring_physician: '', clinical_indication: '' })
  const [err, setErr] = useState('')
  const { data: results } = useAsync(() => (q.length > 1 ? list<Patient>(`/patients/?search=${encodeURIComponent(q)}`) : Promise.resolve([])), [q])
  if (!open) return <div className="row"><button onClick={() => setOpen(true)}>+ New imaging study</button></div>
  return (
    <Card title="New imaging study" actions={<button className="secondary" onClick={() => setOpen(false)}>Close</button>}>
      {patient ? <p>Patient: <b>{patient.full_name}</b> {patient.mrn} <button className="link" onClick={() => setPatient(null)}>change</button></p> : <>
        <input placeholder="Search patient" value={q} onChange={(e) => setQ(e.target.value)} />
        <ul>{results?.map((p) => <li key={p.id}><button className="link" onClick={() => setPatient(p)}>{p.full_name} {p.mrn}</button></li>)}</ul></>}
      <div className="form-grid">
        <label className="field"><span>Modality</span><select value={f.modality} onChange={(e) => setF({ ...f, modality: e.target.value })}>{['CR', 'DX', 'CT', 'MR', 'US', 'MG', 'OT'].map((m) => <option key={m}>{m}</option>)}</select></label>
        <label className="field"><span>Body part</span><input value={f.body_part} onChange={(e) => setF({ ...f, body_part: e.target.value })} /></label>
        <label className="field"><span>Description</span><input value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></label>
        <label className="field"><span>Referring physician</span><input value={f.referring_physician} onChange={(e) => setF({ ...f, referring_physician: e.target.value })} /></label>
        <label className="field wide"><span>Clinical indication</span><input value={f.clinical_indication} onChange={(e) => setF({ ...f, clinical_indication: e.target.value })} /></label>
      </div>
      <ErrorBox error={err} />
      <button disabled={!patient} onClick={async () => { try { const s = await api('/radiology/studies/', { body: { ...f, patient: patient!.id } }); onCreated(s.id) } catch (x: any) { setErr(x.message) } }}>Create study</button>
    </Card>
  )
}
