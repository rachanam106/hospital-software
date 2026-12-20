import { useState } from 'react'
import { useAuth } from '../auth'
import { ErrorBox } from '../components/ui'

export default function Login() {
  const { login } = useAuth()
  const [u, setU] = useState('')
  const [p, setP] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  return (
    <div className="center">
      <form className="card login" onSubmit={async (e) => {
        e.preventDefault(); setBusy(true); setErr('')
        try { await login(u, p) } catch (x: any) { setErr(x.message) } finally { setBusy(false) }
      }}>
        <h2>ClinicOS</h2>
        <p className="muted">Clinic management and EMR</p>
        <label className="field"><span>Username</span><input autoFocus value={u} onChange={(e) => setU(e.target.value)} autoComplete="username" /></label>
        <label className="field"><span>Password</span><input type="password" value={p} onChange={(e) => setP(e.target.value)} autoComplete="current-password" /></label>
        <ErrorBox error={err} />
        <button disabled={busy || !u || !p}>{busy ? 'Signing in…' : 'Sign in'}</button>
        <p className="muted small">Accounts are created by your clinic administrator. Demo deploy: synthetic data only.</p>
      </form>
    </div>
  )
}
