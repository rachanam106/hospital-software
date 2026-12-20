import { useState } from 'react'
import { api, list } from '../api'
import { Badge, Card, ErrorBox, fmtDate, useAsync } from '../components/ui'

export default function Deliveries() {
  const [status, setStatus] = useState('PENDING,SENT')
  const { data, error, reload } = useAsync(() => list(`/radiology/deliveries/?status=${status}`), [status])
  return (
    <>
      <h1>Report delivery tracking</h1>
      <Card actions={<select value={status} onChange={(e) => setStatus(e.target.value)}><option value="PENDING,SENT">Open</option><option value="DELIVERED">Delivered</option><option value="FAILED">Failed</option><option value="">All</option></select>}>
        <ErrorBox error={error} />
        <table><thead><tr><th>Created</th><th>Accession</th><th>Patient</th><th>Version</th><th>Method</th><th>Recipient</th><th>Status</th><th></th></tr></thead>
          <tbody>{data?.map((d: any) => <tr key={d.id}><td>{fmtDate(d.created_at)}</td><td>{d.report_study_accession}</td><td>{d.patient_name}</td><td>v{d.version_number}{!d.is_current && <span className="warn-text"> (superseded)</span>}</td><td>{d.method}</td><td>{d.recipient}</td><td><Badge value={d.status} /></td>
            <td className="row">{['SENT', 'DELIVERED', 'FAILED'].filter((s) => s !== d.status).map((s) => <button key={s} className="link" onClick={async () => { await api(`/radiology/deliveries/${d.id}/`, { method: 'PATCH', body: { status: s } }); reload() }}>{s.toLowerCase()}</button>)}</td></tr>)}
            {data?.length === 0 && <tr><td colSpan={8} className="muted">Nothing here.</td></tr>}</tbody></table>
      </Card>
    </>
  )
}
