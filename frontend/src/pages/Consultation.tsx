import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, list, openFile } from '../api'
import { useAuth } from '../auth'
import { Badge, Card, DynamicField, ErrorBox, useAsync } from '../components/ui'
import type { Visit } from '../types'

const blankItem = { medicine: '', dosage: '', route: 'Oral', frequency: '', duration: '', instructions: '' }

export default function Consultation() {
  const { visitId } = useParams()
  const { me } = useAuth()
  const nav = useNavigate()
  const cfg = me!.specialty_config!
  const { data: visit, error: verr, reload: reloadVisit } = useAsync(() => api<Visit>(`/visits/${visitId}/`), [visitId])
  const [c, setC] = useState<any>(null)
  const [err, setErr] = useState('')
  const [saved, setSaved] = useState('')

  useEffect(() => {
    if (!visit) return
    list(`/consultations/?visit=${visit.id}`).then((r) => setC(r[0] || { patient: visit.patient, visit: visit.id, chief_complaint: '', history_of_present_illness: '', observations: {}, clinical_notes: '', diagnosis: '', plan: '', follow_up_date: null, status: 'DRAFT' }))
  }, [visit])

  if (verr) return <ErrorBox error={verr} />
  if (!visit || !c) return <div>Loading…</div>
  const locked = c.status === 'FINAL'
  const set = (k: string) => (e: any) => setC({ ...c, [k]: e.target.value })

  const save = async () => {
    setErr(''); setSaved('')
    const body = { ...c, follow_up_date: c.follow_up_date || null }
    try {
      const r = await api(c.id ? `/consultations/${c.id}/` : '/consultations/', { method: c.id ? 'PATCH' : 'POST', body })
      setC(r); setSaved('Saved.')
      return r
    } catch (x: any) { setErr(x.message) }
  }

  return (
    <>
      <h1>Consultation: <Link to={`/patients/${visit.patient}`}>{visit.patient_name}</Link> <span className="muted">{visit.patient_mrn}</span></h1>
      <p className="muted">Queue #{visit.queue_number} · <Badge value={visit.status} /> · {cfg.label} template</p>
      <Card title="Clinical notes" actions={<Badge value={c.status} />}>
        <div className="form-grid">
          <label className="field wide"><span>Chief complaint</span><textarea rows={2} disabled={locked} value={c.chief_complaint} onChange={set('chief_complaint')} /></label>
          <label className="field wide"><span>History of present illness</span><textarea rows={3} disabled={locked} value={c.history_of_present_illness} onChange={set('history_of_present_illness')} /></label>
          {cfg.consultation_fields.filter((f) => f.key !== 'chief_complaint').map((f) => (
            <DynamicField key={f.key} field={f} disabled={locked} value={c.observations?.[f.key]} onChange={(v) => setC({ ...c, observations: { ...c.observations, [f.key]: v } })} />
          ))}
          <label className="field wide"><span>Clinical notes</span><textarea rows={3} disabled={locked} value={c.clinical_notes} onChange={set('clinical_notes')} /></label>
          <label className="field wide"><span>Diagnosis</span><textarea rows={2} disabled={locked} value={c.diagnosis} onChange={set('diagnosis')} /></label>
          <label className="field wide"><span>Plan</span><textarea rows={2} disabled={locked} value={c.plan} onChange={set('plan')} /></label>
          <label className="field"><span>Follow-up date</span><input type="date" disabled={locked} value={c.follow_up_date || ''} onChange={set('follow_up_date')} /></label>
        </div>
        <ErrorBox error={err} />{saved && <div className="ok">{saved}</div>}
        {!locked && <div className="row"><button onClick={save}>Save draft</button>
          <button className="secondary" disabled={!c.id} onClick={async () => { if (await save()) { try { setC(await api(`/consultations/${c.id}/finalize/`, { method: 'POST' })) } catch (x: any) { setErr(x.message) } } }}>Finalize</button></div>}
      </Card>
      {c.id ? <>
        <PrescriptionBox patient={visit.patient} consultation={c.id} />
        <InvestigationBox patient={visit.patient} consultation={c.id} types={cfg.investigation_types} />
      </> : <p className="muted">Save the consultation to add prescriptions and investigations.</p>}
      {visit.status === 'IN_CONSULTATION' && <button onClick={async () => { await api(`/visits/${visit.id}/status/`, { body: { status: 'COMPLETED' } }); reloadVisit(); nav('/queue') }}>Complete visit</button>}
    </>
  )
}

function PrescriptionBox({ patient, consultation }: { patient: number; consultation: number }) {
  const { data, reload } = useAsync(() => list(`/prescriptions/?patient=${patient}`), [patient])
  const [items, setItems] = useState<any[]>([{ ...blankItem }])
  const [advice, setAdvice] = useState('')
  const [err, setErr] = useState('')
  const mine = data?.filter((r: any) => r.consultation === consultation) || []
  const upd = (i: number, k: string, v: string) => setItems(items.map((it, j) => (j === i ? { ...it, [k]: v } : it)))
  return (
    <Card title="Prescription">
      {mine.map((r: any) => <div key={r.id} className="rx">{r.items.map((i: any) => <div key={i.id}>• {i.medicine} {i.dosage} {i.route} {i.frequency} {i.duration} {i.instructions}</div>)}<button className="link" onClick={() => openFile(`/prescriptions/${r.id}/pdf/`)}>Print / PDF</button></div>)}
      <table><thead><tr><th>Medicine</th><th>Dosage</th><th>Route</th><th>Frequency</th><th>Duration</th><th>Instructions</th><th></th></tr></thead>
        <tbody>{items.map((it, i) => <tr key={i}>{Object.keys(blankItem).map((k) => <td key={k}><input value={it[k]} onChange={(e) => upd(i, k, e.target.value)} /></td>)}<td><button className="link" onClick={() => setItems(items.filter((_, j) => j !== i))}>✕</button></td></tr>)}</tbody></table>
      <div className="row"><button className="secondary" onClick={() => setItems([...items, { ...blankItem }])}>+ Medicine</button></div>
      <label className="field"><span>Advice</span><textarea rows={2} value={advice} onChange={(e) => setAdvice(e.target.value)} /></label>
      <ErrorBox error={err} />
      <button onClick={async () => { setErr(''); try { await api('/prescriptions/', { body: { patient, consultation, advice, items: items.filter((i) => i.medicine.trim()) } }); setItems([{ ...blankItem }]); setAdvice(''); reload() } catch (x: any) { setErr(x.message) } }}>Issue prescription</button>
    </Card>
  )
}

const IMAGING_HINT = /x-?ray|mri|ct|ultra|opg|iopa|cbct|mammo|doppler|densit/i

function InvestigationBox({ patient, consultation, types }: { patient: number; consultation: number; types: string[] }) {
  const { data, reload } = useAsync(() => list(`/investigations/?patient=${patient}`), [patient])
  const [f, setF] = useState({ test_name: '', category: 'LAB', modality: '', body_part: '', clinical_indication: '', priority: 'ROUTINE' })
  const [err, setErr] = useState('')
  const mine = data?.filter((i: any) => i.consultation === consultation) || []
  return (
    <Card title="Investigations">
      <ul>{mine.map((i: any) => <li key={i.id}>{i.test_name} {i.modality && `(${i.modality} ${i.body_part})`} <Badge value={i.status} /> {i.result_text}</li>)}</ul>
      <div className="form-grid">
        <label className="field"><span>Test</span><input list="inv-types" value={f.test_name} onChange={(e) => { const t = e.target.value; setF({ ...f, test_name: t, category: IMAGING_HINT.test(t) ? 'IMAGING' : f.category }) }} />
          <datalist id="inv-types">{types.map((t) => <option key={t} value={t} />)}</datalist></label>
        <label className="field"><span>Category</span><select value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })}><option value="LAB">Laboratory</option><option value="IMAGING">Imaging</option><option value="OTHER">Other</option></select></label>
        {f.category === 'IMAGING' && <>
          <label className="field"><span>Modality</span><select value={f.modality} onChange={(e) => setF({ ...f, modality: e.target.value })}><option value="">-</option>{['CR', 'DX', 'CT', 'MR', 'US', 'MG', 'OT'].map((m) => <option key={m}>{m}</option>)}</select></label>
          <label className="field"><span>Body part</span><input value={f.body_part} onChange={(e) => setF({ ...f, body_part: e.target.value })} /></label></>}
        <label className="field"><span>Priority</span><select value={f.priority} onChange={(e) => setF({ ...f, priority: e.target.value })}><option>ROUTINE</option><option>URGENT</option><option>STAT</option></select></label>
        <label className="field wide"><span>Clinical indication</span><input value={f.clinical_indication} onChange={(e) => setF({ ...f, clinical_indication: e.target.value })} /></label>
      </div>
      <ErrorBox error={err} />
      <button disabled={!f.test_name} onClick={async () => { setErr(''); try { await api('/investigations/', { body: { ...f, patient, consultation } }); setF({ ...f, test_name: '', body_part: '', clinical_indication: '' }); reload() } catch (x: any) { setErr(x.message) } }}>Request investigation</button>
    </Card>
  )
}
