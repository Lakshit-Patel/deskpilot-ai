import {useEffect, useLayoutEffect, useRef, useState, type ReactNode} from 'react'
import {ArrowUp, ArrowUpRight, BookOpen, CalendarDays, Headphones, Laptop, LogOut, Menu, MessageSquare, Plus, ShieldCheck, X, LoaderCircle} from 'lucide-react'
import {Microphone, type Voice} from './Voice'
import {healthy} from './api'
import {useChat} from './useChat'
import {Brand} from './App'
import Messages from './Messages'

const suggestions = [
  {title:'Leave balance', icon:CalendarDays, question:'What is my leave balance?'},
  {title:'IT assets', icon:Laptop, question:'Show me my assigned assets.'},
  {title:'Company policies', icon:BookOpen, question:'What is our remote work policy?'},
  {title:'IT support', icon:Headphones, question:'How do I open a support ticket?'},
]

function Health() {
  const [status,setStatus] = useState('Checking')
  useEffect(()=>{
    const session = new AbortController()
    async function poll(){
      const ok = await healthy(session.signal).catch(()=>false)
      if(!session.signal.aborted) setStatus(ok?'Connected':'Offline')
    }
    void poll()
    const interval = setInterval(poll,30000)
    return ()=>{clearInterval(interval);session.abort()}
  },[])
  return <small className="health" data-status={status} role="status">{status}</small>
}

function Welcome({ask,disabled}:{ask:(text:string)=>void;disabled:boolean}) {
  return <section className="welcome">
    <svg className="flight" viewBox="0 0 240 96" aria-hidden="true">
      <path d="M3 78C64 92 109 39 77 39C39 39 66 104 135 45" fill="none" stroke="#528bde" strokeWidth="1.6" strokeDasharray="5 5"/>
      <path fill="#589aff" d="M98 36 177 6 134 50Z"/>
      <path fill="#215bc5" d="M134 50 177 6 126 48 126 70Z"/>
      <path fill="#347cf4" d="M134 50 177 6 154 80Z"/>
      <path fill="#85baff" d="M134 50 126 70 142 62Z"/>
    </svg>
    <h1>How can I help you today?</h1>
    <p>Ask about HR policies, your leave, or IT support.</p>
    <div className="grid sm:grid-cols-2 gap-3 text-left">
      {suggestions.map(({title,icon:Icon,question})=><button disabled={disabled} className="suggestion" key={title} onClick={()=>ask(question)}>
        <span><Icon size={21}/></span><strong>{title}</strong><ArrowUpRight size={17}/>
      </button>)}
    </div>
  </section>
}

function Composer({send,disabled,voice}:{send:(text:string)=>void;disabled:boolean;voice:Voice}) {
  const [text,setText] = useState('')
  const [recording,setRecording] = useState(false)
  const input = useRef<HTMLTextAreaElement>(null)
  function submit(){
    if(disabled || recording || !text.trim() || text.length>1000) return
    send(text)
    setText('')
  }
  return <footer>
    <div className="composer">
      <textarea autoFocus value={text} maxLength={1000} rows={1} placeholder="Ask DeskPilot anything about HR or IT…"
        ref={input} readOnly={recording} aria-label="Message DeskPilot" onChange={e=>setText(e.target.value)}
        onKeyDown={e=>{
          if(e.key==='Enter' && !e.shiftKey && !e.nativeEvent.isComposing){
            e.preventDefault()
            if(!e.repeat) submit()
          }
        }}/>
      <Microphone {...voice} disabled={disabled} onBusy={setRecording} insert={value=>{
        setText(old=>[old,value].filter(Boolean).join(' '))
        input.current?.focus()
      }}/>
      <button className="primary" aria-label="Send message" disabled={disabled || recording || text.length>1000 || !text.trim()} onClick={submit}>
        {disabled?<LoaderCircle className="animate-spin"/>:<ArrowUp size={21}/>}
      </button>
    </div>
    <small><ShieldCheck size={14}/>{text.length>1000?'Shorten your message to 1,000 characters.':'Avoid sharing passwords or sensitive personal information.'}</small>
  </footer>
}

export default function Workspace({code,token,theme,logout}:{
  code:string; token:string; theme:ReactNode; logout:(expired?:boolean)=>void
}) {
  const {chats,active,select,turns,busy,submit,preview,cancel} = useChat(token,()=>logout(true))
  const approved = useRef(false)
  const voice = {token,expire:()=>logout(true),consent:()=>{
    if(!approved.current) approved.current = window.confirm(
      'Listen sends the selected answer to Microsoft Edge TTS, an external service. Allow playback for this session?')
    return approved.current
  }}
  const drawer = useRef<HTMLDialogElement>(null)
  const scroll = useRef<HTMLDivElement>(null)
  const follow = useRef(true)
  function navigate(id:number){
    follow.current = true
    select(id)
    drawer.current?.close()
  }
  useLayoutEffect(()=>{
    const box = scroll.current
    if(box && follow.current) box.scrollTop = box.scrollHeight
  },[active,turns])
  const sidebar = <div className="rail">
    <div className="flex justify-between items-center"><Brand/><button className="mobile" aria-label="Close navigation" onClick={()=>drawer.current?.close()}><X/></button></div>
    <button className="new" onClick={()=>navigate(0)}><Plus/> New chat</button>
    <h2>Recent chats</h2>
    <nav aria-label="Session chats">
      {!chats.length && <p>Your chats will appear here.</p>}
      {chats.map(c=><button key={c.id} aria-current={active===c.id?'page':undefined} onClick={()=>navigate(c.id)}>
        <MessageSquare size={16}/><span className="truncate">{c.turns[0].question}</span></button>)}
    </nav>
    <div className="profile flex items-center gap-2">
      <b>{code.slice(1)}</b><div className="mr-auto">{code}<small>Synthetic demo</small></div>
      {theme}<button aria-label="Sign out" title="Sign out" onClick={()=>logout()}><LogOut/></button>
    </div>
  </div>
  return <div className="workspace flex">
    <aside>{sidebar}</aside>
    <dialog ref={drawer} aria-label="Navigation">{sidebar}</dialog>
    <main className="flex flex-col flex-1 min-w-0">
      <header className="flex items-center gap-3">
        <button className="mobile" aria-label="Open navigation" onClick={()=>drawer.current?.showModal()}><Menu/></button>
        <strong className="mr-auto">HR &amp; IT Assistant</strong><Health/>
      </header>
      <div className="scroll" ref={scroll} onScroll={e=>{
        const box=e.currentTarget
        follow.current=box.scrollHeight-box.clientHeight-box.scrollTop<90
      }}>
        {!turns.length ? <Welcome disabled={busy!==null} ask={q=>void submit(q)}/> :
          <section className="thread" role="log">
            {turns.map(({question,reply},i)=><div key={active+'-'+i}>
              <div className="user">{question}</div>
              {reply?<Messages voice={voice} reply={reply} cancel={cancel} confirm={preview && i===turns.length-1 && busy===null ?
                ()=>void submit('Confirm ticket creation',preview) : undefined}/>:
                <div className="flex items-center gap-3" role="status"><LoaderCircle className="animate-spin"/>Working on your request…</div>}
            </div>)}
          </section>}
      </div>
      {busy!==null && busy!==active && <button className="mx-auto" onClick={()=>navigate(busy)}>View active request</button>}
      <Composer voice={voice} key={active} disabled={busy!==null} send={q=>{follow.current=true;void submit(q)}}/>
    </main>
  </div>
}
