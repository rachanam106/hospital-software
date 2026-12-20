import { NavLink, Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from './auth'
import { api } from './api'
import Login from './pages/Login'
import ChangePassword from './pages/ChangePassword'
import Dashboard from './pages/Dashboard'
import Patients from './pages/Patients'
import PatientDetail from './pages/PatientDetail'
import Appointments from './pages/Appointments'
import Queue from './pages/Queue'
import Consultation from './pages/Consultation'
import RadiologyWorklist from './pages/RadiologyWorklist'
import StudyDetail from './pages/StudyDetail'
import Deliveries from './pages/Deliveries'
import Billing from './pages/Billing'
import Staff from './pages/Staff'
import Settings from './pages/Settings'
import AuditLog from './pages/AuditLog'
import type { Me } from './types'

export default function App() {
  const { me, loading } = useAuth()
  if (loading) return <div className="center">Loading…</div>
  if (!me) return <Login />
  if (me.must_change_password) return <ChangePassword forced />
  if (!me.clinic) return <div className="center">Your account is not linked to an active clinic.</div>
  return <Shell />
}

function Shell() {
  const { me, can, hasModule, logout, setMe } = useAuth()
  const m = me!
  const nav: [string, string, boolean][] = [
    ['/', 'Dashboard', true],
    ['/patients', 'Patients', can('view_demographics')],
    ['/appointments', 'Appointments', can('front_desk', 'clinical') && hasModule('appointments')],
    ['/queue', 'Queue', can('front_desk', 'clinical', 'billing')],
    ['/radiology', 'Radiology', can('imaging_view') && hasModule('radiology')],
    ['/deliveries', 'Report delivery', can('report_deliver') && hasModule('radiology')],
    ['/billing', 'Billing', can('billing')],
    ['/staff', 'Staff', can('manage_staff')],
    ['/settings', 'Clinic settings', can('manage_clinic')],
    ['/audit', 'Audit log', can('view_audit')],
  ]
  return (
    <div className="shell">
      <aside>
        <div className="brand">ClinicOS</div>
        <div className="clinic-name">{m.clinic!.name}</div>
        <div className="muted small">{m.specialty_config?.label}</div>
        {m.clinics.length > 1 && (
          <select value={m.clinic!.id} onChange={async (e) => setMe(await api<Me>('/auth/switch-clinic/', { body: { clinic_id: Number(e.target.value) } }))}>
            {m.clinics.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        )}
        <nav>
          {nav.filter((n) => n[2]).map(([to, label]) => (
            <NavLink key={to} to={to} end={to === '/'}>{label}</NavLink>
          ))}
        </nav>
        <div className="me">
          <div>{m.first_name || m.username} {m.last_name}</div>
          <div className="muted small">{m.roles.join(', ')}</div>
          <NavLink to="/password">Change password</NavLink>
          <button className="link" onClick={logout}>Log out</button>
        </div>
        <div className="demo-note">Demo system. Synthetic data only.</div>
      </aside>
      <main>
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/patients" element={<Patients />} />
          <Route path="/patients/:id" element={<PatientDetail />} />
          <Route path="/appointments" element={<Appointments />} />
          <Route path="/queue" element={<Queue />} />
          <Route path="/consult/:visitId" element={<Consultation />} />
          <Route path="/radiology" element={<RadiologyWorklist />} />
          <Route path="/radiology/studies/:id" element={<StudyDetail />} />
          <Route path="/deliveries" element={<Deliveries />} />
          <Route path="/billing" element={<Billing />} />
          <Route path="/staff" element={<Staff />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="/audit" element={<AuditLog />} />
          <Route path="/password" element={<ChangePassword />} />
          <Route path="*" element={<Navigate to="/" />} />
        </Routes>
      </main>
    </div>
  )
}
