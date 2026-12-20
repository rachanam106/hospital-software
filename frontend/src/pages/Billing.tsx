import { useState } from 'react'
import { api, list, openFile } from '../api'
import { useAuth } from '../auth'
import { Badge, Card, ErrorBox, Stat, fmtDate, useAsync } from '../components/ui'
import type { Patient } from '../types'

export default function Billing() {
  const { can } = useAuth()
  const [status, setStatus] = useState('')
  const [sel, setSel] = useState<any>(null)
  const [creating, setCreating] = useState(false)
  const { data: bills, error, reload } = useAsync(() => list(`/billing/bills/?status=${status}`), [status])
  const { data: summary, reload: reloadSummary } = useAsync(() => api('/billing/summary/'))
  const refresh = () => { reload(); reloadSummary() }
  return (
    <>
      <h1>Billing</h1>
      {summary && <Card title={`Last 30 days (${summary.from} to ${summary.to})`}><div className="stats">
        <Stat label="Collected (₹)" value={summary.collected} /><Stat label="Today (₹)" value={summary.collected_today} />
        <Stat label="Cash (₹)" value={summary.by_method.CASH || '0.00'} /><Stat label="UPI (₹)" value={summary.by_method.UPI || '0.00'} />
        <Stat label="Outstanding (₹)" value={summary.outstanding} /></div></Card>}
      {can('manage_clinic', 'billing') && <Services />}
      <div className="row"><button onClick={() => setCreating(true)}>+ New bill</button></div>
      {creating && <NewBill onDone={(b) => { setCreating(false); setSel(b); refresh() }} onCancel={() => setCreating(false)} />}
      {sel && <BillDetail bill={sel} onChange={(b) => { setSel(b); refresh() }} onClose={() => setSel(null)} />}
      <Card title="Bills" actions={<select value={status} onChange={(e) => setStatus(e.target.value)}><option value="">All</option><option value="DRAFT">Draft</option><option value="ISSUED,PARTIALLY_PAID">Unpaid</option><option value="PAID">Paid</option><option value="CANCELLED">Cancelled</option></select>}>
        <ErrorBox error={error} />
        <table><thead><tr><th>No.</th><th>Date</th><th>Patient</th><th>Total</th><th>Balance</th><th>Status</th></tr></thead>
          <tbody>{bills?.map((b: any) => <tr key={b.id} className="clickable" onClick={() => setSel(b)}><td>{b.bill_number}</td><td>{fmtDate(b.created_at)}</td><td>{b.patient_name} <span className="muted">{b.patient_mrn}</span></td><td>₹{b.total}</td><td>₹{b.balance}</td><td><Badge value={b.status} /></td></tr>)}</tbody></table>
      </Card>
    </>
  )
}

function Services() {
  const [open, setOpen] = useState(false)
  const { data, reload } = useAsync(() => list('/billing/services/'), [])
  const [f, setF] = useState({ code: '', name: '', category: '', price: '' })
  const [err, setErr] = useState('')
  if (!open) return <div className="row"><button className="secondary" onClick={() => setOpen(true)}>Service catalogue ({data?.length ?? 0})</button></div>
  return (
    <Card title="Service catalogue" actions={<button className="secondary" onClick={() => setOpen(false)}>Close</button>}>
      <table><thead><tr><th>Code</th><th>Name</th><th>Category</th><th>Price</th><th>Active</th></tr></thead>
        <tbody>{data?.map((s: any) => <tr key={s.id}><td>{s.code}</td><td>{s.name}</td><td>{s.category}</td><td>₹{s.price}</td><td><input type="checkbox" checked={s.is_active} onChange={async () => { await api(`/billing/services/${s.id}/`, { method: 'PATCH', body: { is_active: !s.is_active } }); reload() }} /></td></tr>)}</tbody></table>
      <div className="row">{(['code', 'name', 'category', 'price'] as const).map((k) => <input key={k} placeholder={k} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} />)}
        <button onClick={async () => { setErr(''); try { await api('/billing/services/', { body: f }); setF({ code: '', name: '', category: '', price: '' }); reload() } catch (x: any) { setErr(x.message) } }}>Add</button></div>
      <ErrorBox error={err} />
    </Card>
  )
}

function NewBill({ onDone, onCancel }: { onDone: (b: any) => void; onCancel: () => void }) {
  const [q, setQ] = useState('')
  const [patient, setPatient] = useState<Patient | null>(null)
  const { data: results } = useAsync(() => (q.length > 1 ? list<Patient>(`/patients/?search=${encodeURIComponent(q)}`) : Promise.resolve([])), [q])
  const { data: services } = useAsync(() => list('/billing/services/?active=1'))
  const [items, setItems] = useState<any[]>([])
  const [discount, setDiscount] = useState('0')
  const [err, setErr] = useState('')
  const total = items.reduce((s, i) => s + Number(i.unit_price || 0) * Number(i.quantity || 1), 0) - Number(discount || 0)
  return (
    <Card title="New bill" actions={<button className="secondary" onClick={onCancel}>Close</button>}>
      {patient ? <p>Patient: <b>{patient.full_name}</b> {patient.mrn} <button className="link" onClick={() => setPatient(null)}>change</button></p> : <>
        <input placeholder="Search patient" value={q} onChange={(e) => setQ(e.target.value)} />
        <ul>{results?.map((p) => <li key={p.id}><button className="link" onClick={() => setPatient(p)}>{p.full_name} {p.mrn}</button></li>)}</ul></>}
      <div className="row"><select value="" onChange={(e) => { const s = services?.find((x: any) => x.id === Number(e.target.value)); if (s) setItems([...items, { service: s.id, description: s.name, unit_price: s.price, quantity: 1 }]) }}>
        <option value="">+ Add service…</option>{services?.map((s: any) => <option key={s.id} value={s.id}>{s.name} (₹{s.price})</option>)}</select>
        <button className="secondary" onClick={() => setItems([...items, { description: '', unit_price: '', quantity: 1 }])}>+ Custom item</button></div>
      <table><thead><tr><th>Item</th><th>Qty</th><th>Unit price</th><th></th></tr></thead>
        <tbody>{items.map((it, i) => <tr key={i}>
          <td><input value={it.description} onChange={(e) => setItems(items.map((x, j) => j === i ? { ...x, description: e.target.value } : x))} /></td>
          <td><input type="number" min={1} value={it.quantity} onChange={(e) => setItems(items.map((x, j) => j === i ? { ...x, quantity: Number(e.target.value) } : x))} /></td>
          <td><input value={it.unit_price} onChange={(e) => setItems(items.map((x, j) => j === i ? { ...x, unit_price: e.target.value } : x))} /></td>
          <td><button className="link" onClick={() => setItems(items.filter((_, j) => j !== i))}>✕</button></td></tr>)}</tbody></table>
      <label className="field"><span>Discount (₹)</span><input value={discount} onChange={(e) => setDiscount(e.target.value)} /></label>
      <p><b>Total: ₹{total.toFixed(2)}</b></p>
      <ErrorBox error={err} />
      <button disabled={!patient || !items.length} onClick={async () => { setErr(''); try { onDone(await api('/billing/bills/', { body: { patient: patient!.id, discount, items } })) } catch (x: any) { setErr(x.message) } }}>Create draft bill</button>
    </Card>
  )
}

function BillDetail({ bill, onChange, onClose }: { bill: any; onChange: (b: any) => void; onClose: () => void }) {
  const [pay, setPay] = useState({ amount: '', method: 'CASH', reference: '' })
  const [err, setErr] = useState('')
  const act = async (fn: () => Promise<any>) => { setErr(''); try { onChange(await fn()) } catch (x: any) { setErr(x.message) } }
  return (
    <Card title={<>{bill.bill_number} <Badge value={bill.status} /></>} actions={<><button className="secondary" onClick={() => openFile(`/billing/bills/${bill.id}/pdf/`)}>PDF</button><button className="secondary" onClick={onClose}>Close</button></>}>
      <p>{bill.patient_name} <span className="muted">{bill.patient_mrn}</span></p>
      <table><thead><tr><th>Item</th><th>Qty</th><th>Price</th><th>Amount</th></tr></thead>
        <tbody>{bill.items.map((i: any) => <tr key={i.id}><td>{i.description}</td><td>{i.quantity}</td><td>₹{i.unit_price}</td><td>₹{i.amount}</td></tr>)}</tbody></table>
      <p>Subtotal ₹{bill.subtotal} · Discount ₹{bill.discount} · <b>Total ₹{bill.total}</b> · Paid ₹{bill.amount_paid} · <b>Balance ₹{bill.balance}</b></p>
      {bill.payments.length > 0 && <ul>{bill.payments.map((p: any) => <li key={p.id}>{fmtDate(p.received_at)}: ₹{p.amount} by {p.method} {p.reference} ({p.received_by_name})</li>)}</ul>}
      {bill.status === 'DRAFT' && <div className="row"><button onClick={() => act(() => api(`/billing/bills/${bill.id}/issue/`, { method: 'POST' }))}>Issue bill</button>
        <button className="secondary" onClick={() => { const reason = prompt('Reason for cancelling?'); if (reason) act(() => api(`/billing/bills/${bill.id}/cancel/`, { body: { reason } })) }}>Cancel bill</button></div>}
      {['ISSUED', 'PARTIALLY_PAID'].includes(bill.status) && <div className="row">
        <input placeholder={`Amount (max ${bill.balance})`} value={pay.amount} onChange={(e) => setPay({ ...pay, amount: e.target.value })} />
        <select value={pay.method} onChange={(e) => setPay({ ...pay, method: e.target.value })}><option>CASH</option><option>UPI</option><option>CARD</option><option>OTHER</option></select>
        {pay.method !== 'CASH' && <input placeholder="Transaction reference" value={pay.reference} onChange={(e) => setPay({ ...pay, reference: e.target.value })} />}
        <button onClick={() => act(async () => { const b = await api(`/billing/bills/${bill.id}/payments/`, { body: pay }); setPay({ amount: '', method: 'CASH', reference: '' }); return b })}>Record payment</button></div>}
      <ErrorBox error={err} />
    </Card>
  )
}
