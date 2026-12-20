import { Link } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../auth'
import { Card, ErrorBox, Stat, useAsync } from '../components/ui'

export default function Dashboard() {
  const { me, can } = useAuth()
  const { data, error } = useAsync(() => api('/dashboard/'))
  const w = data?.widgets || {}
  return (
    <>
      <h1>Good day, {me!.first_name || me!.username}</h1>
      <p className="muted">{me!.clinic!.name} · {data?.specialty?.label} dashboard</p>
      {can('manage_clinic') && !me!.clinic!.setup_completed && (
        <div className="notice">Finish setting up your clinic: <Link to="/settings">open the setup wizard</Link>.</div>
      )}
      <ErrorBox error={error} />
      <div className="grid">
        {w.queue && <Card title="Today's queue"><div className="stats"><Stat label="Waiting" value={w.queue.waiting} /><Stat label="In consultation" value={w.queue.in_consultation} /><Stat label="Completed" value={w.queue.completed} /></div><Link to="/queue">Open queue →</Link></Card>}
        {w.appointments_today !== undefined && <Card title="Appointments today"><Stat label="booked" value={w.appointments_today} /><Link to="/appointments">Appointments →</Link></Card>}
        {w.my_queue !== undefined && <Card title="My patients"><Stat label="waiting for me" value={w.my_queue} /><Stat label="pending investigations" value={w.pending_investigations} /></Card>}
        {w.imaging && <Card title="Imaging worklist"><div className="stats"><Stat label="Awaiting images" value={w.imaging.awaiting_images} /><Stat label="Unreported" value={w.imaging.unreported} /></div><Link to="/radiology">Worklist →</Link></Card>}
        {w.reports && <Card title="Reports"><div className="stats"><Stat label="Drafts" value={w.reports.drafts} /><Stat label="Amending" value={w.reports.amending} /><Stat label="Awaiting release" value={w.reports.awaiting_release} /></div></Card>}
        {w.pending_delivery !== undefined && <Card title="Report delivery"><Stat label="pending / sent" value={w.pending_delivery} /><Link to="/deliveries">Track →</Link></Card>}
        {w.billing && <Card title="Billing"><div className="stats"><Stat label="Collected today (₹)" value={w.billing.collected_today} /><Stat label="Unpaid bills" value={w.billing.unpaid_bills} /></div><Link to="/billing">Billing →</Link></Card>}
        {w.staff_count !== undefined && <Card title="Staff"><Stat label="active members" value={w.staff_count} /><Link to="/staff">Manage →</Link></Card>}
      </div>
    </>
  )
}
