import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, list } from '../api'
import { useAuth } from '../auth'
import { Badge, Card, ErrorBox, useAsync } from '../components/ui'

const today = () => new Date().toISOString().slice(0, 10)

export default function Appointments() {
  const { can } = useAuth()
  const [date, setDate] = useState(today())
  const [mine, setMine] = useState(!can('front_desk'))
  const [err, setErr] = useState('')
  const { data, error, reload } = useAsync(() => list(`/appointments/?date=${date}${mine ? '&mine=1' : ''}`), [date, mine])
  const act = async (id: number, a: string) => { setErr(''); try { await api(`/appointments/${id}/${a}/`, { method: 'POST' }); reload() } catch (x: any) { setErr(x.message) } }
  return (
    <>
      <h1>Appointments</h1>
      <Card actions={<><input type="date" value={date} onChange={(e) => setDate(e.target.value)} /><label className="row"><input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} /> Only mine</label></>} title="Schedule">
        <p className="muted small">Book new appointments from a patient's page.</p>
        <ErrorBox error={error || err} />
        <table><thead><tr><th>Time</th><th>Patient</th><th>Doctor</th><th>Status</th><th></th></tr></thead>
          <tbody>{data?.map((a: any) => (
            <tr key={a.id}><td>{new Date(a.scheduled_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</td>
              <td><Link to={`/patients/${a.patient}`}>{a.patient_name}</Link> <span className="muted">{a.patient_mrn}</span></td><td>{a.doctor_name}</td><td><Badge value={a.status} /></td>
              <td>{can('front_desk') && a.status === 'SCHEDULED' && <div className="row">
                <button onClick={() => act(a.id, 'check-in')}>Check in</button>
                <button className="secondary" onClick={() => act(a.id, 'no-show')}>No-show</button>
                <button className="secondary" onClick={() => act(a.id, 'cancel')}>Cancel</button></div>}</td></tr>
          ))}{data?.length === 0 && <tr><td colSpan={5} className="muted">No appointments.</td></tr>}</tbody></table>
      </Card>
    </>
  )
}
