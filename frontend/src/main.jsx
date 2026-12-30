import { createRoot } from 'react-dom/client'
import { useEffect, useState } from 'react'
import './style.css'

const day = n => { const d = new Date(); d.setDate(d.getDate()+n); return d.toLocaleDateString('en-CA') }
async function api(path, body) {
  const res = await fetch('/api/'+path, body && {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)})
  const data = await res.json().catch(()=>({error:'Server not reachable. Is the Python backend running?'}))
  if (!res.ok) throw new Error(data.error || 'Request failed')
  return data
}
const Table = ({head, rows}) => <div className="scroll"><table><thead><tr>{head.map(h=><th key={h}>{h}</th>)}</tr></thead>
  <tbody>{rows.length ? rows.map((r,i)=><tr key={i}>{r.map((c,j)=><td key={j}>{c}</td>)}</tr>) : <tr><td colSpan={head.length}>Nothing here yet.</td></tr>}</tbody></table></div>

const TABS = ['Dashboard','Book','Front desk','Housekeeping','Channels']

function App() {
  const [tab,setTab] = useState('Dashboard')
  const [d,setD] = useState(null)
  const [msg,setMsg] = useState('')
  const [f,setF] = useState({guest:'',email:'',check_in:day(0),check_out:day(1),channel:'Direct'})
  const [free,setFree] = useState([])
  const [task,setTask] = useState({room_id:'',title:''})

  const load = async () => {
    const [dash,res,tasks,channels] = await Promise.all(['dashboard','reservations','tasks','channels'].map(p=>api(p)))
    setD({dash,res,tasks,channels})
  }
  useEffect(()=>{ load().catch(e=>setMsg(e.message)) },[])
  const run = async fn => { try { setMsg(''); await fn(); await load() } catch(e) { setMsg(e.message) } }
  const search = () => run(async()=>setFree(await api(`search?check_in=${f.check_in}&check_out=${f.check_out}`)))
  const field = (k,label,type='text') => <label>{label}<input type={type} value={f[k]} onChange={e=>{setF({...f,[k]:e.target.value}); setFree([])}}/></label>

  return <main>
    <header><h1>Nexgile-TravAI</h1>
      <nav>{TABS.map(t=><button key={t} aria-current={t===tab} onClick={()=>{setTab(t);setMsg('')}}>{t}</button>)}</nav></header>
    {msg && <p role="alert">{msg}</p>}
    {!d ? <p>Loading…</p> : <>
    {tab==='Dashboard' && <>
      <p className="stats">Occupancy <b>{d.dash.occupancy}%</b> ADR <b>₹{d.dash.adr}</b> RevPAR <b>₹{d.dash.revpar}</b></p>
      <Table head={['Room','Type','Status','Rate','Suggested','']} rows={d.dash.rooms.map(r=>[r.number,r.type,<span className={r.status}>{r.status}</span>,'₹'+r.rate,'₹'+r.suggested,
        <button onClick={()=>run(()=>api(`rooms/${r.id}/apply-rate`,{rate:r.suggested}))}>Apply rate</button>])}/>
      <h2>Loyalty points</h2><Table head={['Guest','Points']} rows={d.dash.loyalty.map(l=>[l.email,l.points])}/></>}
    {tab==='Book' && <>
      <div className="form">{field('guest','Guest name')}{field('email','Email','email')}{field('check_in','Check-in','date')}{field('check_out','Check-out','date')}
        <label>Channel<select value={f.channel} onChange={e=>setF({...f,channel:e.target.value})}>{d.channels.map(c=><option key={c.id}>{c.name}</option>)}</select></label>
        <button onClick={search}>Search rooms</button></div>
      <Table head={['Room','Type','Per night','']} rows={free.map(r=>[r.number,r.type,'₹'+r.rate,
        <button onClick={()=>run(async()=>{await api('reservations',{...f,room_id:r.id}); setFree([]); setTab('Front desk')})}>Book room</button>])}/></>}
    {tab==='Front desk' && <Table head={['Guest','Room','Dates','Channel','Status','Actions']} rows={d.res.map(r=>[r.guest,r.room,`${r.check_in} to ${r.check_out}`,r.channel,r.status.replace('_',' '),
      (r.status==='booked'?[['checkin','Check in'],['cancel','Cancel']]:r.status==='checked_in'?[['checkout','Check out']]:[]).map(([a,l])=><button key={a} onClick={()=>run(()=>api(`reservations/${r.id}/${a}`,{}))}>{l}</button>)])}/>}
    {tab==='Housekeeping' && <>
      <div className="form"><label>Room<select value={task.room_id} onChange={e=>setTask({...task,room_id:e.target.value})}><option value="">Choose</option>{d.dash.rooms.map(r=><option key={r.id} value={r.id}>{r.number}</option>)}</select></label>
        <label>Request<input value={task.title} onChange={e=>setTask({...task,title:e.target.value})}/></label>
        <button onClick={()=>run(async()=>{await api('tasks',{title:task.title,room_id:Number(task.room_id)}); setTask({room_id:'',title:''})})}>Add request</button></div>
      <Table head={['Room','Task','Status','']} rows={d.tasks.map(t=>[t.room,t.title,t.status,t.status==='open'&&<button onClick={()=>run(()=>api(`tasks/${t.id}/done`,{}))}>Mark done</button>])}/></>}
    {tab==='Channels' && <Table head={['Channel','Commission','Bookings','Net revenue','Sales']} rows={d.channels.map(c=>[c.name,c.commission+'%',c.bookings,'₹'+Math.round(c.net),
      <button onClick={()=>run(()=>api(`channels/${c.id}/toggle`,{}))}>{c.stop_sell?'Open sales':'Stop sales'}</button>])}/>}
    </>}
  </main>
}
createRoot(document.getElementById('root')).render(<App/>)
