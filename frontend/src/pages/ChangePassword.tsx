import { useState } from 'react'
import { api } from '../api'
import { useAuth } from '../auth'
import { Card, ErrorBox } from '../components/ui'
import type { Me } from '../types'

export default function ChangePassword({ forced }: { forced?: boolean }) {
  const { setMe, logout } = useAuth()
  const [cur, setCur] = useState('')
  const [n1, setN1] = useState('')
  const [n2, setN2] = useState('')
  const [err, setErr] = useState('')
  const [ok, setOk] = useState(false)
  const form = (
    <form onSubmit={async (e) => {
      e.preventDefault(); setErr('')
      if (n1 !== n2) return setErr('New passwords do not match.')
      try { setMe(await api<Me>('/auth/change-password/', { body: { current_password: cur, new_password: n1 } })); setOk(true); setCur(''); setN1(''); setN2('') }
      catch (x: any) { setErr(x.message) }
    }}>
      {forced && <p>You must set a new password before continuing.</p>}
      <label className="field"><span>Current password</span><input type="password" value={cur} onChange={(e) => setCur(e.target.value)} /></label>
      <label className="field"><span>New password (min 10 characters)</span><input type="password" value={n1} onChange={(e) => setN1(e.target.value)} /></label>
      <label className="field"><span>Repeat new password</span><input type="password" value={n2} onChange={(e) => setN2(e.target.value)} /></label>
      <ErrorBox error={err} />
      {ok && <div className="ok">Password changed.</div>}
      <div className="row"><button>Change password</button>{forced && <button type="button" className="secondary" onClick={logout}>Log out</button>}</div>
    </form>
  )
  return forced ? <div className="center"><div className="card login"><h2>Set a new password</h2>{form}</div></div> : <Card title="Change password">{form}</Card>
}
