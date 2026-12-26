import {useState} from 'react'
import {Copy, BookOpen, Ticket, ChevronDown, Navigation} from 'lucide-react'
import {Listen, type Voice} from './Voice'
import type {Reply} from './api'

const labels = {policy:'Policy', assets:'IT assets', leave:'Leave balance', status:'Ticket status',
  create:'IT support', outside:'Outside scope', security:'Security', error:'Service error'}

export default function Messages({reply, confirm, cancel,voice}:{reply:Reply; confirm?:()=>void;cancel:()=>void;voice:Voice}) {
  const [feedback,setFeedback] = useState('')
  const preview = reply.status === 'confirmation_required'
  return <article className="flex gap-3">
    <div className="bot"><Navigation size={17} fill="currentColor"/></div>
    <div className="min-w-0 flex-1">
      <div className="flex items-center gap-3 mb-2"><strong>DeskPilot AI</strong><small>{labels[reply.route]}</small></div>
      {preview ? <div className="preview">
        <strong className="flex gap-2 items-center"><Ticket/>Ticket preview</strong>
        <p>{reply.answer}</p>
        {confirm ? <><small>Valid for up to two minutes. Cancel dismisses this preview locally.</small>
          <div className="flex gap-3 mt-4"><button className="primary" onClick={confirm}>Confirm</button>
          <button className="secondary" onClick={cancel}>Cancel</button></div></> : <small>Preview closed</small>}
      </div> : <>
        {reply.status !== 'ok' && <strong className="warning">{reply.status==='error'?'Service error':reply.route==='policy'?'Insufficient evidence':'Request declined'}</strong>}
        <p>{reply.answer}</p>
      </>}
      {!!reply.citations.length && <details>
        <summary><BookOpen/> Sources ({reply.citations.length}) <ChevronDown/></summary>
        <ol aria-label="Policy citations">{reply.citations.map((c,i)=><li className="source" key={i}>
          <strong>{c.policy_id} · {c.title}</strong>
          <div>{c.section}</div><small>{c.source}</small>
        </li>)}</ol>
      </details>}
      <div className="flex flex-wrap items-center mt-2"><button className="icon" aria-label="Copy response" title="Copy response" onClick={async()=>{
        try { await navigator.clipboard.writeText(reply.answer); setFeedback('Copied') }
        catch { setFeedback('Copy unavailable') }
      }}><Copy/></button>
      {reply.speech_ref && <Listen {...voice} reference={reply.speech_ref}/>}
      <small role="status">{feedback}</small></div>
    </div>
  </article>
}
