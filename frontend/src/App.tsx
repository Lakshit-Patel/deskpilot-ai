import {useEffect, useRef, useState} from 'react'
import {ArrowRight, ChevronDown, Eye, EyeOff, LoaderCircle, Moon, Sun} from 'lucide-react'
import {login} from './api'
import Workspace from './Workspace'

type Session = {code:string; token:string}

export function Brand() {
  return <div className="brand flex items-center gap-3">
    <svg width="36" height="36" viewBox="0 0 40 40" aria-hidden="true">
      <rect width="40" height="40" rx="11" fill="#316fea"/>
      <path d="M6 17 33 7 23 33 18 22Z" fill="white"/>
      <path d="M18 22 33 7 15 20Z" fill="#87baff"/>
    </svg>
    <div>DeskPilot <span>AI</span><small>Intelligent HR &amp; IT Helpdesk</small></div>
  </div>
}

function Login({start, expired}:{start:(session:Session)=>void;expired:boolean}) {
  const [code,setCode] = useState('E101')
  const [visible,show] = useState(false)
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState(expired ? 'Session expired. Please sign in again.' : '')
  const current = useRef<AbortController|null>(null)
  useEffect(()=>()=>current.current?.abort(),[])
  return <main className="login grid place-items-center">
    <form onSubmit={async e=>{
      e.preventDefault()
      if(current.current) return
      const controller = new AbortController()
      current.current = controller
      setBusy(true)
      setError('')
      try {
        const password = String(new FormData(e.currentTarget).get('password'))
        const token = await login(code,password,controller.signal)
        if(!controller.signal.aborted) start({code,token})
      } catch(err) {
        setError(err instanceof Error ? err.message : 'Sign-in failed.')
      } finally {
        current.current = null
        setBusy(false)
      }
    }}>
      <Brand/>
      <h1>Welcome back</h1>
      <p>Sign in to your helpdesk workspace.</p>
      <label htmlFor="code">Employee ID</label>
      <div className="field"><select id="code" disabled={busy} value={code} onChange={e=>setCode(e.target.value)}>
        {['E101','E102','E103','E104','E105'].map(id=><option key={id}>{id}</option>)}
      </select><ChevronDown className="pointer-events-none"/></div>
      <label htmlFor="password">Demo password</label>
      <div className="field"><input type={visible?'text':'password'} name="password" id="password" required maxLength={256} autoComplete="off" disabled={busy} placeholder="Enter demo password"/>
        <button type="button" aria-label={visible?'Hide password':'Show password'} onClick={()=>show(!visible)}>{visible?<EyeOff/>:<Eye/>}</button>
      </div>
      {error && <p role="alert">{error}</p>}
      <button className="primary w-full" disabled={busy}>{busy?<><LoaderCircle className="animate-spin"/>Signing in…</>:<>Sign in <ArrowRight/></>}</button>
      <small>Demo workspace · Synthetic employee accounts only</small>
    </form>
  </main>
}

export default function App() {
  const [session, setSession] = useState<Session>()
  const [expired,setExpired] = useState(false)
  useEffect(()=>{
    if (!session) return
    // Match the local demo token lifetime. FastAPI still validates each request.
    const timer = window.setTimeout(()=>{
      setExpired(true)
      setSession(undefined)
    },600_000)
    return ()=>window.clearTimeout(timer)
  },[session])
  const [light,toggle] = useState(false)
  const theme = <button className="icon" aria-label={light?'Use dark theme':'Use light theme'} title={light?'Dark mode':'Light mode'} onClick={()=>toggle(!light)}>{light?<Moon/>:<Sun/>}</button>
  return <div className={light?'light shell':'shell'}>
    {session ? <Workspace {...session} theme={theme} logout={(timeout=false)=>{
      setExpired(timeout)
      setSession(undefined)
    }}/> : <><div className="absolute top-5 right-5">{theme}</div><Login start={setSession} expired={expired}/></>}
  </div>
}
