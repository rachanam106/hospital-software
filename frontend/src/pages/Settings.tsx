import { useState } from 'react'
import { api } from '../api'
import { useAuth } from '../auth'
import { Card, ErrorBox, useAsync } from '../components/ui'

/** Clinic info + the short specialty setup wizard (FR-CONF-02/04). */
export default function Settings() {
  const { me, refresh } = useAuth()
  const c = me!.clinic!
  const { data: specialties } = useAsync(() => api<any[]>('/specialties/'))
  const [step, setStep] = useState(c.setup_completed ? 0 : 1)
  const [f, setF] = useState({ name: c.name, address: c.address, phone: c.phone, email: c.email, registration_number: c.registration_number, specialty: c.specialty })
  const [err, setErr] = useState('')
  const [ok, setOk] = useState('')
  const save = async (extra: object = {}) => {
    setErr(''); setOk('')
    try { await api('/clinic/', { method: 'PATCH', body: { ...f, ...extra } }); await refresh(); setOk('Saved.'); return true } catch (x: any) { setErr(x.message); return false }
  }
  const sel = specialties?.find((s) => s.key === f.specialty)
  const info = (
    <div className="form-grid">
      {(['name', 'phone', 'email', 'registration_number'] as const).map((k) => <label key={k} className="field"><span>{k.replace('_', ' ')}</span><input value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></label>)}
      <label className="field wide"><span>Address</span><textarea rows={2} value={f.address} onChange={(e) => setF({ ...f, address: e.target.value })} /></label>
    </div>
  )
  const specialtyPicker = (
    <>
      <div className="spec-grid">{specialties?.map((s) => <button key={s.key} className={`spec ${f.specialty === s.key ? 'on' : ''}`} onClick={() => setF({ ...f, specialty: s.key })}><b>{s.label}</b><span className="small">{s.modules.join(' · ')}</span></button>)}</div>
      {sel && <p className="muted small">Dashboard: {sel.dashboard_widgets.join(', ')}. Consultation form: {sel.consultation_fields.map((x: any) => x.label).join(', ')}.</p>}
    </>
  )
  if (step > 0) return (
    <>
      <h1>Clinic setup ({step}/3)</h1>
      <Card>
        {step === 1 && <><h3>Clinic details</h3>{info}</>}
        {step === 2 && <><h3>Choose your specialty</h3><p className="muted">This sets your dashboard, consultation forms and modules. You can change it later.</p>{specialtyPicker}</>}
        {step === 3 && <><h3>All set</h3><p>Next, add your staff from the Staff page and assign their roles.</p></>}
        <ErrorBox error={err} />
        <div className="row">
          {step > 1 && <button className="secondary" onClick={() => setStep(step - 1)}>Back</button>}
          {step < 3 && <button onClick={async () => { if (await save()) setStep(step + 1) }}>Next</button>}
          {step === 3 && <button onClick={async () => { if (await save({ setup_completed: true })) setStep(0) }}>Finish setup</button>}
        </div>
      </Card>
    </>
  )
  return (
    <>
      <h1>Clinic settings</h1>
      <Card title="Clinic details">{info}</Card>
      <Card title="Specialty">{specialtyPicker}</Card>
      <ErrorBox error={err} />{ok && <div className="ok">{ok}</div>}
      <div className="row"><button onClick={() => save()}>Save settings</button><button className="secondary" onClick={() => setStep(1)}>Run setup wizard</button></div>
    </>
  )
}
