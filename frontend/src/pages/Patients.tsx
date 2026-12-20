import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, list } from '../api'
import { useAuth } from '../auth'
import { Card, ErrorBox, useAsync } from '../components/ui'
import type { Patient } from '../types'

const empty = { first_name: '', last_name: '', date_of_birth: '', sex: 'U', phone: '', email: '', address: '', guardian_name: '', emergency_contact: '', blood_group: '' }

export function PatientForm({ initial, onSaved, onCancel }: { initial?: Partial<Patient>; onSaved: (p: Patient) => void; onCancel?: () => void }) {
  const [f, setF] = useState<any>({ ...empty, ...initial })
  const [err, setErr] = useState('')
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.value })
  return (
    <form className="form-grid" onSubmit={async (e) => {
      e.preventDefault(); setErr('')
      const body = { ...f, date_of_birth: f.date_of_birth || null }
      try { onSaved(await api<Patient>(initial?.id ? `/patients/${initial.id}/` : '/patients/', { method: initial?.id ? 'PATCH' : 'POST', body })) }
      catch (x: any) { setErr(x.message) }
    }}>
      <label className="field"><span>First name *</span><input required value={f.first_name} onChange={set('first_name')} /></label>
      <label className="field"><span>Last name</span><input value={f.last_name} onChange={set('last_name')} /></label>
      <label className="field"><span>Date of birth</span><input type="date" value={f.date_of_birth || ''} onChange={set('date_of_birth')} /></label>
      <label className="field"><span>Sex</span><select value={f.sex} onChange={set('sex')}><option value="F">Female</option><option value="M">Male</option><option value="O">Other</option><option value="U">Unknown</option></select></label>
      <label className="field"><span>Phone</span><input value={f.phone} onChange={set('phone')} /></label>
      <label className="field"><span>Email</span><input type="email" value={f.email} onChange={set('email')} /></label>
      <label className="field"><span>Guardian</span><input value={f.guardian_name} onChange={set('guardian_name')} /></label>
      <label className="field"><span>Emergency contact</span><input value={f.emergency_contact} onChange={set('emergency_contact')} /></label>
      <label className="field"><span>Blood group</span><input value={f.blood_group} onChange={set('blood_group')} /></label>
      <label className="field wide"><span>Address</span><textarea rows={2} value={f.address} onChange={set('address')} /></label>
      <ErrorBox error={err} />
      <div className="row wide"><button>Save patient</button>{onCancel && <button type="button" className="secondary" onClick={onCancel}>Cancel</button>}</div>
    </form>
  )
}

export default function Patients() {
  const { can } = useAuth()
  const [q, setQ] = useState('')
  const [adding, setAdding] = useState(false)
  const { data, error, reload } = useAsync(() => list<Patient>(`/patients/?search=${encodeURIComponent(q)}`), [q])
  return (
    <>
      <h1>Patients</h1>
      <Card title="Search" actions={can('front_desk', 'clinical') && <button onClick={() => setAdding(true)}>+ Register patient</button>}>
        <input placeholder="Name, phone or MRN" value={q} onChange={(e) => setQ(e.target.value)} />
      </Card>
      {adding && <Card title="Register patient"><PatientForm onSaved={() => { setAdding(false); reload() }} onCancel={() => setAdding(false)} /></Card>}
      <ErrorBox error={error} />
      <Card>
        <table>
          <thead><tr><th>MRN</th><th>Name</th><th>Age/Sex</th><th>Phone</th></tr></thead>
          <tbody>
            {data?.map((p) => (
              <tr key={p.id}><td><Link to={`/patients/${p.id}`}>{p.mrn}</Link></td><td><Link to={`/patients/${p.id}`}>{p.full_name}</Link></td><td>{p.age ?? '-'} / {p.sex}</td><td>{p.phone}</td></tr>
            ))}
            {data?.length === 0 && <tr><td colSpan={4} className="muted">No patients found.</td></tr>}
          </tbody>
        </table>
      </Card>
    </>
  )
}
