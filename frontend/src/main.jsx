import React,{useEffect,useRef,useState} from 'react'
import {createRoot} from 'react-dom/client'
import './style.css'
const API='http://localhost:8000'
function App(){
  const [w,setW]=useState(),[sel,setSel]=useState(1),[tab,setTab]=useState('World'),[tool,setTool]=useState('select'),[msg,setMsg]=useState(''),[find,setFind]=useState(''),[zoom,setZoom]=useState(1)
  const cv=useRef()
  const post=async(path,body)=>{try{const r=await fetch(API+path,{method:'POST',headers:{'Content-Type':'application/json'},body:body&&JSON.stringify(body)});setMsg(r.ok?'Done':(await r.json()).detail.toString())}catch{setMsg('Backend is not reachable')}}
  useEffect(()=>{let s,t,off=false;const go=()=>{s=new WebSocket('ws://localhost:8000/ws');s.onmessage=e=>setW(JSON.parse(e.data));s.onclose=()=>{if(!off)t=setTimeout(go,1000)}};go();return()=>{off=true;clearTimeout(t);s.close()}},[])
  useEffect(()=>{const c=cv.current?.getContext('2d');if(!c||!w)return
    w.terrain.forEach((row,y)=>row.forEach((t,x)=>{c.fillStyle=['#4d7a46','#2d6196','#2d5535','#747a82'][t];c.fillRect(x*16,y*16,16,16);if(w.food[y][x]>=1){c.fillStyle='#e0566f';c.fillRect(x*16+5,y*16+6,4,4);c.fillRect(x*16+10,y*16+9,3,3)}}))
    w.humans.forEach(h=>{const [x,y]=h.pos.map(v=>v*16);c.fillStyle=h.id===sel?'#4db8ff':'#10151f';c.fillRect(x+3,y+1,10,14);c.fillStyle='#f0c9a0';c.fillRect(x+5,y+3,6,5);c.fillStyle=h.sex==='F'?'#f29e4c':'#e9e4d6';c.fillRect(x+4,y+8,8,6)})
    if((w.tick%24)>17){c.fillStyle='#08103055';c.fillRect(0,0,768,512)}},[w,sel,tab])
  if(!w)return <p className="load">Connecting. Start the backend on port 8000.</p>
  const h=w.humans.find(p=>p.id===sel)
  const click=e=>{const b=e.target.getBoundingClientRect(),x=Math.min(47,Math.floor((e.clientX-b.left)/b.width*48)),y=Math.min(31,Math.floor((e.clientY-b.top)/b.height*32))
    if(tool==='select'){const p=w.humans.find(p=>p.pos[0]===x&&p.pos[1]===y);if(p)setSel(p.id)}else post('/api/god',{kind:tool,x,y})}
  const bar=(k,v)=><label key={k}>{k}<meter max="100" value={v}/><b>{Math.round(v)}</b></label>
  return <>
    <header><h1>Project Civilization</h1>{['World','Humans','Evolution','Timeline'].map(t=><button key={t} aria-pressed={tab===t} onClick={()=>setTab(t)}>{t}</button>)}<span>Seed {w.seed}, day {Math.floor(w.tick/24)}, {w.humans.length} alive, {w.weather}</span></header>
    <main><section>
      {tab==='World'&&<><div className="map"><canvas ref={cv} width="768" height="512" style={{width:zoom*100+'%'}} onClick={click}/></div>
        <p>Map click <select value={tool} onChange={e=>setTool(e.target.value)}><option value="select">selects a person</option><option value="food">adds food</option><option value="water">adds water</option><option value="forest">adds forest</option></select> Zoom <input type="range" min="1" max="3" step=".25" value={zoom} onChange={e=>setZoom(+e.target.value)}/></p>
        <p>{['clear','drought','storm','flood','wildfire','disease','human'].map(k=><button key={k} onClick={()=>post('/api/god',{kind:k})}>{k==='human'?'Create person':k}</button>)} Temperature {w.temp}° <input type="range" min="-10" max="50" value={w.temp} onChange={e=>post('/api/god',{kind:'temperature',value:+e.target.value})}/></p></>}
      {tab==='Humans'&&<><input placeholder="Search by name" value={find} onChange={e=>setFind(e.target.value)}/><table><tbody>{w.humans.filter(p=>p.name.toLowerCase().includes(find.toLowerCase())).map(p=><tr key={p.id} onClick={()=>setSel(p.id)}><td><button>{p.name}</button></td><td>{p.sex}, {Math.floor(p.age)} years</td><td>Generation {p.gen}</td><td>{p.action}</td></tr>)}</tbody></table></>}
      {tab==='Evolution'&&<><p>{w.births} births, {w.deaths} deaths</p>{['pop','happiness'].map(k=><div key={k}><h3>{k==='pop'?'Population':'Average happiness'}</h3><svg viewBox="0 0 200 60" preserveAspectRatio="none"><polyline points={w.history.map((d,i)=>`${i},${60-d[k]/Math.max(1,...w.history.map(z=>z[k]))*55}`).join(' ')}/></svg></div>)}<h3>Average genes</h3>{Object.entries(w.history.at(-1)?.genes||{}).map(([k,v])=>bar(k,v*100))}</>}
      {tab==='Timeline'&&<ul>{[...w.events].reverse().map((e,i)=><li key={i}>Day {Math.floor(e.tick/24)}: {e.text}</li>)}</ul>}
    </section>
    <aside>{h?<><h2>{h.name}</h2><p>{h.sex}, age {h.age.toFixed(1)}, generation {h.gen}{h.pregnant&&', pregnant'}. Doing: {h.action}</p>
      {['health','hunger','thirst','energy','happiness','sadness','fear','anger','loneliness','stress'].map(k=>bar(k,h[k]))}
      <h3>Personality</h3>{Object.entries(h.personality).map(([k,v])=>bar(k,v*100))}
      <h3>Neural network</h3><p>24, 64, 32, 15 neurons. {h.updates} updates, loss {h.loss.toFixed(3)}, last reward {h.reward.toFixed(2)}, total {h.total.toFixed(0)}. Weight norms {h.weightNorm.map(n=>n.toFixed(2)).join(', ')}.</p>
      <p>Actions: {Object.entries(h.counts).sort((a,b)=>b[1]-a[1]).slice(0,5).map(a=>a.join(' ')).join(', ')}</p>
      <h3>Relationships</h3>{Object.entries(h.rel).slice(0,8).map(([id,r])=><p key={id}>Person {id}: trust {r.trust.toFixed(0)}, friendship {r.friendship.toFixed(0)}, attraction {r.attraction.toFixed(0)}</p>)}
      <p>Parents: {h.parents.join(', ')||'founder'}</p><h3>Memories</h3>{h.memories.slice(0,6).map((m,i)=><p key={i}>{m.text}</p>)}
      <button onClick={()=>post('/api/god',{kind:'remove',id:h.id})}>Remove person</button></>:<p>Select a living person.</p>}</aside></main>
    <footer><button onClick={()=>post('/api/control',{running:!w.running,speed:w.speed})}>{w.running?'Pause':'Play'}</button>{[1,2,5,10,50,100].map(n=><button key={n} aria-pressed={w.speed===n} onClick={()=>post('/api/control',{running:w.running,speed:n})}>{n}x</button>)}
      <button onClick={()=>post('/api/world/save')}>Save</button><button onClick={()=>confirm('Replace this world with the save?')&&post('/api/world/load')}>Load</button><button onClick={()=>{const s=prompt('Seed for the new world','7');if(s!==null)post('/api/world/create?seed='+(parseInt(s)||0))}}>New world</button><span role="status">{msg}</span></footer></>
}
createRoot(document.getElementById('root')).render(<App/>)
