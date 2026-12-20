import { useState } from 'react'
import { list } from '../api'
import { Card, ErrorBox, fmtDate, useAsync } from '../components/ui'

export default function AuditLog() {
  const [action, setAction] = useState('')
  const { data, error } = useAsync(() => list(`/audit-events/?action=${encodeURIComponent(action)}`), [action])
  return (
    <>
      <h1>Audit log</h1>
      <Card actions={<input placeholder="Filter by action prefix, e.g. report." value={action} onChange={(e) => setAction(e.target.value)} />}>
        <ErrorBox error={error} />
        <table><thead><tr><th>When</th><th>User</th><th>Action</th><th>Object</th><th>Details</th><th>IP</th></tr></thead>
          <tbody>{data?.map((e: any) => <tr key={e.id}><td>{fmtDate(e.created_at)}</td><td>{e.username || '-'}</td><td><code>{e.action}</code></td><td>{e.object_type} {e.object_id}</td><td className="small">{Object.keys(e.details).length ? JSON.stringify(e.details) : ''}</td><td className="small">{e.ip_address}</td></tr>)}</tbody></table>
      </Card>
    </>
  )
}
