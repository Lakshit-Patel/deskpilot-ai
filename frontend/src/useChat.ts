import {useEffect, useRef, useState} from 'react'
import {Expired, send, type Reply} from './api'
import {submissionGuard} from './session'

export type Turn = { question:string; reply?:Reply }
type Chat = {id:number; turns:Turn[]}
type Pending = {id:number; reference:string}

export function useChat(token:string, expire:()=>void) {
  const [chats,setChats] = useState<Chat[]>([])
  const [active,select] = useState(0)
  const [busy,setBusy] = useState<number|null>(null)
  const [pending,setPending] = useState<Pending>()
  const live = useRef<Pending | undefined>(undefined)
  function updatePending(value?:Pending) {
    live.current = value
    setPending(value)
  }
  const request = useRef<AbortController|null>(null)
  const sequence = useRef(0)
  const accept = useRef(submissionGuard())
  useEffect(() => () => request.current?.abort(), [])
  const turns = chats.find(c => c.id === active)?.turns ?? []

  async function submit(text:string, approval?:Pending) {
    const question = text.trim()
    if (!question || request.current || (approval && (approval !== live.current || approval.id !== active))) return
    const id = active || ++sequence.current
    if (!approval && !accept.current(question,id)) return
    const controller = new AbortController()
    request.current = controller
    select(id)
    setBusy(id)
    if (approval || live.current?.id === id) updatePending()
    const next = [...turns,{question}]
    setChats(old => [{id,turns:next}, ...old.filter(c => c.id !== id)])
    let reply:Reply
    try {
      reply = await send(token,controller.signal,question,approval?.reference)
    } catch (error) {
      if (controller.signal.aborted) return
      if (error instanceof Expired) return expire()
      reply = {route:'error',status:'error',citations:[],answer:
        (error instanceof Error ? error.message : 'Service unavailable.') +
        (approval ? ' Check existing tickets before opening another.' : '')}
    } finally {
      request.current = null
      setBusy(null)
    }
    if (controller.signal.aborted) return
    if (reply.confirmation) {
      updatePending({id,reference:reply.confirmation})
      const {answer,route,status,citations} = reply
      reply = {answer,route,status,citations}
    }
    setChats(old => old.map(c => c.id === id ? {id,turns:[...turns,{question,reply}]} : c))
  }

  return {chats,active,select,turns,busy,submit,
    preview:pending?.id === active ? pending : undefined,
    cancel:()=>updatePending()}
}
