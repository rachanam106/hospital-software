import { useState } from 'react'
import { api, list } from '../api'
import { useAuth } from '../auth'
import { Card, ErrorBox, useAsync } from '../components/ui'

const ROLES = ['OWNER', 'ADMIN', 'DOCTOR', 'RADIOLOGIST', 'RECEPTIONIST', 'BILLING']
const blank = { username: '', first_name: '', last_name: '', email: '', phone: '', roles: [] as string[], department: '', specialization: '', temporary_password: '' }

export default function Staff() {
  const { me } = useAuth()
  const isOwner = me!.roles.includes('OWNER')
  const { data, error, reload } = useAsync(() => list('/staff/'))
  const [f, setF] = useState({ ...blank })
  const [err, setErr] = useState('')
  const [ok, setOk] = useState('')
  const roleOpts = ROLES.filter((r) => r !== 'OWNER' || isOwner)
  const toggle = (roles: string[], r: string) => (roles.includes(r) ? roles.filter((x) => x !== r) : [...roles, r])
  return (
    <>
      <h1>Staff</h1>
      <Card title="Add staff member">
        <div className="form-grid">
          {(['username', 'first_name', 'last_name', 'email', 'phone', 'department', 'specialization'] as const).map((k) => <label key={k} className="field"><span>{k.replace('_', ' ')}</span><input value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></label>)}
          <label className="field"><span>Temporary password</span><input type="text" value={f.temporary_password} onChange={(e) => setF({ ...f, temporary_password: e.target.value })} /></label>
          <div className="field wide"><span>Roles</span><div className="row">{roleOpts.map((r) => <label key={r}><input type="checkbox" checked={f.roles.includes(r)} onChange={() => setF({ ...f, roles: toggle(f.roles, r) })} /> {r}</label>)}</div></div>
        </div>
        <p className="muted small">The new user must change this password at first login. Receptionists never see clinical data.</p>
        <ErrorBox error={err} />{ok && <div className="ok">{ok}</div>}
        <button onClick={async () => { setErr(''); setOk(''); try { await api('/staff/', { body: f }); setOk(`Created ${f.username}.`); setF({ ...blank }); reload() } catch (x: any) { setErr(x.message) } }}>Create account</button>
      </Card>
      <Card title="Team">
        <ErrorBox error={error} />
        <table><thead><tr><th>User</th><th>Name</th><th>Roles</th><th>Specialization</th><th>Status</th><th></th></tr></thead>
          <tbody>{data?.map((m: any) => <tr key={m.id}><td>{m.username}{m.must_change_password && <span className="muted small"> (pending first login)</span>}</td><td>{m.first_name} {m.last_name}</td>
            <td><div className="row">{roleOpts.map((r) => <label key={r} className="small"><input type="checkbox" checked={m.roles.includes(r)} disabled={m.roles.includes('OWNER') && !isOwner}
              onChange={async () => { setErr(''); try { await api(`/staff/${m.id}/`, { method: 'PATCH', body: { roles: toggle(m.roles, r) } }); reload() } catch (x: any) { setErr(x.message) } }} />{r}</label>)}</div></td>
            <td>{m.specialization}</td><td>{m.is_active ? 'Active' : 'Inactive'}</td>
            <td>{m.username !== me!.username && <button className="link" onClick={async () => { setErr(''); try { await api(`/staff/${m.id}/`, { method: 'PATCH', body: { is_active: !m.is_active } }); reload() } catch (x: any) { setErr(x.message) } }}>{m.is_active ? 'Deactivate' : 'Reactivate'}</button>}</td></tr>)}</tbody></table>
      </Card>
    </>
  )
}
