import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, list, openFile } from '../api'
import { useAuth } from '../auth'
import { Badge, Card, ErrorBox, fmtDate, useAsync } from '../components/ui'
import type { Doctor, Patient } from '../types'
import { PatientForm } from './Patients'

export default function PatientDetail() {
  const { id } = useParams()
  const { can } = useAuth()
  const { data: p, error, setData } = useAsync(() => api<Patient>(`/patients/${id}/`), [id])
  const [editing, setEditing] = useState(false)
  if (error) return <ErrorBox error={error} />
  if (!p) return <div>Loading…</div>
  return (
    <>
      <h1>{p.full_name} <span className="muted">{p.mrn}</span></h1>
      <Card title="Demographics" actions={can('front_desk', 'clinical') && <button className="secondary" onClick={() => setEditing(!editing)}>{editing ? 'Close' : 'Edit'}</button>}>
        {editing ? <PatientForm initial={p} onSaved={(np) => { setData(np); setEditing(false) }} /> : (
          <dl className="dl">
            <dt>Age / Sex</dt><dd>{p.age ?? '-'} / {p.sex}</dd><dt>DOB</dt><dd>{p.date_of_birth || '-'}</dd>
            <dt>Phone</dt><dd>{p.phone || '-'}</dd><dt>Email</dt><dd>{p.email || '-'}</dd>
            <dt>Guardian</dt><dd>{p.guardian_name || '-'}</dd><dt>Emergency</dt><dd>{p.emergency_contact || '-'}</dd>
            <dt>Blood group</dt><dd>{p.blood_group || '-'}</dd><dt>Address</dt><dd>{p.address || '-'}</dd>
          </dl>
        )}
      </Card>
      {can('front_desk') && <FrontDeskActions patient={p} />}
      {can('clinical') && <ClinicalRecord patientId={p.id} />}
    </>
  )
}

function FrontDeskActions({ patient }: { patient: Patient }) {
  const { data: doctors } = useAsync(() => api<Doctor[]>('/staff/doctors/'))
  const [doctor, setDoctor] = useState('')
  const [when, setWhen] = useState('')
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const run = async (fn: () => Promise<unknown>, ok: string) => { setErr(''); setMsg(''); try { await fn(); setMsg(ok) } catch (x: any) { setErr(x.message) } }
  return (
    <Card title="Front desk">
      <div className="row">
        <select value={doctor} onChange={(e) => setDoctor(e.target.value)}>
          <option value="">Choose doctor…</option>
          {doctors?.map((d) => <option key={d.id} value={d.id}>{d.name}{d.specialization ? ` (${d.specialization})` : ''}</option>)}
        </select>
        <button disabled={!doctor} onClick={() => run(() => api('/visits/', { body: { patient: patient.id, doctor: Number(doctor) } }), 'Walk-in registered and added to the queue.')}>Register walk-in</button>
        <input type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} />
        <button disabled={!doctor || !when} onClick={() => run(() => api('/appointments/', { body: { patient: patient.id, doctor: Number(doctor), scheduled_at: new Date(when).toISOString() } }), 'Appointment booked.')}>Book appointment</button>
      </div>
      <ErrorBox error={err} />{msg && <div className="ok">{msg} <Link to="/queue">Open queue</Link></div>}
    </Card>
  )
}

function ClinicalRecord({ patientId }: { patientId: number }) {
  const { can } = useAuth()
  const { data: rec, error, reload } = useAsync(() => api(`/patients/${patientId}/record/`), [patientId])
  const { data: reports } = useAsync(() => list(`/radiology/reports/?patient=${patientId}`), [patientId])
  const [hist, setHist] = useState<any>(null)
  const [herr, setHerr] = useState('')
  if (error) return <ErrorBox error={error} />
  if (!rec) return null
  const h = hist ?? rec.history ?? {}
  const histFields: [string, string][] = [['allergies', 'Allergies'], ['chronic_conditions', 'Chronic conditions'], ['current_medications', 'Current medications'], ['past_medical_history', 'Past medical history'], ['past_surgical_history', 'Past surgical history'], ['family_history', 'Family history'], ['notes', 'Notes']]
  return (
    <>
      <Card title="Medical history" actions={<button className="secondary" onClick={async () => { setHerr(''); try { await api(`/patients/${patientId}/history/`, { method: 'PATCH', body: h }); setHist(null); reload() } catch (x: any) { setHerr(x.message) } }}>Save history</button>}>
        <div className="form-grid">
          {histFields.map(([k, label]) => <label key={k} className="field"><span>{label}</span><textarea rows={2} value={h[k] || ''} onChange={(e) => setHist({ ...h, [k]: e.target.value })} /></label>)}
        </div>
        <ErrorBox error={herr} />
      </Card>
      <Card title="Consultations">
        <table><thead><tr><th>Date</th><th>Doctor</th><th>Complaint</th><th>Diagnosis</th><th>Status</th></tr></thead>
          <tbody>{rec.consultations.map((c: any) => <tr key={c.id}><td>{fmtDate(c.created_at)}</td><td>{c.doctor_name}</td><td>{c.chief_complaint}</td><td>{c.diagnosis}</td><td><Badge value={c.status} /></td></tr>)}</tbody></table>
      </Card>
      <Card title="Prescriptions">
        <table><thead><tr><th>Date</th><th>Doctor</th><th>Medicines</th><th></th></tr></thead>
          <tbody>{rec.prescriptions.map((r: any) => <tr key={r.id}><td>{fmtDate(r.created_at)}</td><td>{r.doctor_name}</td><td>{r.items.map((i: any) => `${i.medicine} ${i.dosage} ${i.frequency} ${i.duration}`).join('; ')}</td><td><button className="link" onClick={() => openFile(`/prescriptions/${r.id}/pdf/`)}>PDF</button></td></tr>)}</tbody></table>
      </Card>
      <Card title="Investigations">
        <table><thead><tr><th>Date</th><th>Test</th><th>Status</th><th>Result</th></tr></thead>
          <tbody>{rec.investigations.map((i: any) => <tr key={i.id}><td>{fmtDate(i.created_at)}</td><td>{i.test_name} {i.modality && `(${i.modality})`}</td><td><Badge value={i.status} /></td><td>{i.result_text}{i.imaging_study_id && can('imaging_view') && <> <Link to={`/radiology/studies/${i.imaging_study_id}`}>study</Link></>}</td></tr>)}</tbody></table>
      </Card>
      <Card title="Imaging & radiology reports">
        <table><thead><tr><th>Accession</th><th>Study</th><th>Status</th><th>Report</th></tr></thead>
          <tbody>{rec.imaging_studies.map((s: any) => {
            const r = reports?.find((x: any) => x.study === s.id)
            return <tr key={s.id}><td>{can('imaging_view') ? <Link to={`/radiology/studies/${s.id}`}>{s.accession_number}</Link> : s.accession_number}</td><td>{s.modality} {s.body_part} {s.description}</td><td><Badge value={s.status} /></td>
              <td>{r ? <>{r.impression} <button className="link" onClick={() => openFile(`/radiology/reports/${r.id}/pdf/`)}>PDF</button></> : '-'}</td></tr>
          })}</tbody></table>
      </Card>
    </>
  )
}
