import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, list } from '../api'
import { useAuth } from '../auth'
import { Badge, Card, ErrorBox, useAsync } from '../components/ui'
import type { Visit } from '../types'

export default function Queue() {
  const { can } = useAuth()
  const nav = useNavigate()
  const [mine, setMine] = useState(can('clinical') && !can('front_desk'))
  const [err, setErr] = useState('')
  const { data, error, reload } = useAsync(() => list<Visit>(`/visits/?date=today${mine ? '&mine=1' : ''}`), [mine])
  const setStatus = async (v: Visit, status: string) => {
    setErr('')
    try { await api(`/visits/${v.id}/status/`, { body: { status } }); reload() } catch (x: any) { setErr(x.message) }
  }
  return (
    <>
      <h1>Today's queue</h1>
      <Card actions={<><label className="row"><input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} /> Only my patients</label><button className="secondary" onClick={reload}>Refresh</button></>}>
        <ErrorBox error={error || err} />
        <table><thead><tr><th>#</th><th>Patient</th><th>Doctor</th><th>Type</th><th>Status</th><th></th></tr></thead>
          <tbody>{data?.map((v) => (
            <tr key={v.id}><td>{v.queue_number}</td><td><Link to={`/patients/${v.patient}`}>{v.patient_name}</Link> <span className="muted">{v.patient_mrn}</span></td><td>{v.doctor_name}</td><td>{v.visit_type.replace('_', '-')}</td><td><Badge value={v.status} /></td>
              <td className="row">
                {can('clinical') && ['CHECKED_IN', 'WAITING', 'IN_CONSULTATION'].includes(v.status) && (
                  <button onClick={async () => { if (v.status !== 'IN_CONSULTATION') await setStatus(v, 'IN_CONSULTATION'); nav(`/consult/${v.id}`) }}>{v.has_consultation ? 'Open consultation' : 'Start consultation'}</button>
                )}
                {can('front_desk') && v.status === 'CHECKED_IN' && <button className="secondary" onClick={() => setStatus(v, 'WAITING')}>Mark waiting</button>}
                {v.status === 'IN_CONSULTATION' && <button className="secondary" onClick={() => setStatus(v, 'COMPLETED')}>Complete</button>}
                {can('front_desk') && ['CHECKED_IN', 'WAITING'].includes(v.status) && <button className="secondary" onClick={() => setStatus(v, 'CANCELLED')}>Cancel</button>}
              </td></tr>
          ))}{data?.length === 0 && <tr><td colSpan={6} className="muted">Nobody in the queue today.</td></tr>}</tbody></table>
      </Card>
    </>
  )
}
