import {useLayoutEffect, useRef, useState} from 'react'
import {LoaderCircle, Mic, Pause, Square, Volume2, X} from 'lucide-react'
import {Expired, PlaybackExpired, speak, transcribe} from './api'
import {acquireMic,attachPlayback} from './session'

export type Voice = {token:string; expire:()=>void; consent:()=>boolean}

function release(stream?:MediaStream) {
  stream?.getTracks().forEach(track=>track.stop())
}

export function Microphone({token,expire,insert,disabled,onBusy}:Voice & {
  insert:(value:string)=>void;disabled:boolean;onBusy:(busy:boolean)=>void
}) {
  const [phase,setPhase] = useState<'idle'|'permission'|'recording'|'processing'>('idle')
  const [seconds,setSeconds] = useState(0)
  const [notice,setNotice] = useState('')
  const current = useRef<AbortController|null>(null)
  useLayoutEffect(()=>()=>current.current?.abort(),[])

  function finish(message=''){
    stopRecording.current = ()=>{}
    current.current?.abort()
    current.current = null
    setNotice(message)
    setPhase('idle')
    onBusy(false)
  }

  async function start(){
    if(current.current) return
    if(!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder==='undefined')
      return setNotice('Recording requires a supported browser on localhost or HTTPS.')
    const controller = new AbortController()
    window.dispatchEvent(new Event('deskpilot:stop-audio'))
    current.current = controller
    const {signal} = controller
    window.addEventListener('pagehide',()=>finish(),{signal})
    window.addEventListener('deskpilot:recording',event=>event.preventDefault(),{signal})
    setNotice('')
    setPhase('permission')
    onBusy(true)
    try {
      const mimeType = ['audio/webm;codecs=opus','audio/ogg;codecs=opus','audio/mp4']
        .find(type=>MediaRecorder.isTypeSupported(type))
      if(!mimeType) return finish('This browser has no supported recording format.')
      const permissionTimer = window.setTimeout(()=>{
        if(!signal.aborted) finish('Microphone permission timed out. Try again.')
      },30000)
      signal.addEventListener('abort',()=>clearTimeout(permissionTimer),{once:true})
      const stream = await acquireMic(signal,navigator.mediaDevices.getUserMedia({audio:true}))
      clearTimeout(permissionTimer)
      if(!stream || signal.aborted) return
      for(const track of stream.getAudioTracks()){
        track.addEventListener('ended',()=>{
          if(!signal.aborted) finish('Microphone disconnected. Recording discarded.')
        },{signal})
      }
      const recorder = new MediaRecorder(stream,{mimeType,audioBitsPerSecond:64000})
      const chunks:Blob[] = []
      let size = 0
      const began = performance.now()
      const timer = window.setInterval(()=>setSeconds(Math.min(60,Math.floor((performance.now()-began)/1000))),250)
      const limit = window.setTimeout(stop,59800)
      let watchdog:number|undefined
      function cleanup(){
        clearTimeout(watchdog)
        clearInterval(timer)
        clearTimeout(limit)
        recorder.ondataavailable = null
        recorder.onstop = null
        recorder.onerror = null
        if(recorder.state!=='inactive'){
          try { recorder.stop() } catch { /* Tracks are released by the session abort. */ }
        }
      }
      signal.addEventListener('abort',cleanup)
      function stop(){
        if(signal.aborted || recorder.state!=='recording') return
        clearTimeout(limit)
        clearInterval(timer)
        setPhase('processing')
        watchdog = window.setTimeout(()=>{
          if(!signal.aborted) finish('Unable to finish recording. Try again.')
        },4000)
        try { recorder.stop() }
        catch { finish('Recording was interrupted.') }
        finally { release(stream) }
      }
      recorder.ondataavailable = e=>{
        if(signal.aborted) return
        size += e.data.size
        if(size > 10*1024*1024) return finish('Recording exceeds 10 MB.')
        chunks.push(e.data)
      }
      recorder.onerror = ()=>{if(!signal.aborted) finish('Recording failed. Check your microphone.')}
      recorder.onstop = async()=>{
        if(signal.aborted) return
        cleanup()
        release(stream)
        if(!size) return finish('No audio captured. Try again.')
        setPhase('processing')
        try {
          const text = await transcribe(token,signal,new Blob(chunks,{type:mimeType}))
          if(signal.aborted) return
          insert(text)
          finish('Review your transcript before sending.')
        } catch(error) {
          if(signal.aborted) return
          if(error instanceof Expired) return expire()
          finish(error instanceof Error ? error.message : 'Transcription unavailable.')
        }
      }
      recorder.start(500)
      stopRecording.current = stop
      setSeconds(0)
      setPhase('recording')
    } catch(error) {
      if(!signal.aborted) finish(error instanceof DOMException && error.name==='NotAllowedError'
        ? 'Microphone permission denied. Check your browser settings.' : 'Microphone unavailable.')
    }
  }
  const stopRecording = useRef<()=>void>(()=>{})
  const recording = phase==='recording'
  return <>
    {phase==='idle' ? <button disabled={disabled} title="Record message" aria-label="Record message" onClick={start}><Mic/></button> :
      <div className="flex items-center gap-1">
        {recording ? <><span className="text-red-400 tabular-nums" aria-label="Recording">● {seconds}s</span>
          <button aria-label="Stop and transcribe" title="Stop and transcribe" onClick={()=>stopRecording.current()}><Square/></button></> :
          <span className="flex items-center gap-2" role="status"><LoaderCircle size={15} className="animate-spin"/>{phase==='permission'?'Allow mic…':'Transcribing…'}</span>}
        <button aria-label="Cancel recording" title="Cancel recording" onClick={()=>finish()}><X/></button>
      </div>}
    {notice && <small role="status" className="voice-note">{notice}</small>}
  </>
}

export function Listen({token,expire,reference,consent}:{reference:string} & Voice) {
  const [expired,setExpired] = useState(false)
  const [state,setState] = useState<'idle'|'loading'|'playing'|'paused'>('idle')
  const [error,setError] = useState('')
  const current = useRef<AbortController|null>(null)
  const player = useRef<HTMLAudioElement|null>(null)
  useLayoutEffect(()=>()=>current.current?.abort(),[])
  function stop(message=''){
    current.current?.abort()
    current.current=null
    player.current=null
    setState('idle')
    setError(message)
  }
  async function toggle(){
    if(!window.dispatchEvent(new Event('deskpilot:recording',{cancelable:true}))){
      setError('Finish dictation first.')
      return
    }
    if(state==='playing'){
      player.current?.pause()
      setState('paused')
      return
    }
    if(state==='loading' || (current.current && state==='idle')) return stop()
    if(state==='paused' && player.current){
      const audio = player.current
      try {
        await audio.play()
        if(player.current===audio) setState('playing')
      } catch {
        if(player.current===audio) stop('Playback unavailable.')
      }
      return
    }
    if(!consent()) return
    window.dispatchEvent(new Event('deskpilot:stop-audio'))
    const controller = new AbortController()
    current.current = controller
    const {signal} = controller
    setError('')
    setState('loading')
    window.addEventListener('deskpilot:stop-audio',()=>stop(),{signal})
    window.addEventListener('pagehide',()=>stop(),{signal})
    try {
      const blob = await speak(token,signal,reference)
      if(signal.aborted) return
      const audio = new Audio()
      player.current = audio
      attachPlayback(signal,audio,blob)
      audio.onended = ()=>{if(!signal.aborted) stop()}
      audio.onerror = ()=>{if(!signal.aborted) stop('Playback unavailable.')}
      await audio.play()
      if(!signal.aborted) setState('playing')
    } catch(err) {
      if(signal.aborted) return
      if(err instanceof Expired) return expire()
      if(err instanceof PlaybackExpired) setExpired(true)
      stop(err instanceof Error && !(err instanceof DOMException) ? err.message : 'Playback unavailable.')
    }
  }
  const label = state==='playing'?'Pause':state==='loading'?'Cancel playback':state==='paused'?'Resume':'Listen'
  if(expired) return <small role="status">{error}</small>
  return <><button onClick={toggle} aria-label={label} title={state==='idle'?'Listen · Sends the answer to Microsoft Edge TTS':label}>
    {state==='loading'?<LoaderCircle className="animate-spin"/>:state==='playing'?<Pause/>:<Volume2/>}
  </button>
    {(state==='paused'||state==='playing') && <button aria-label="Stop playback" title="Stop playback" onClick={()=>stop()}><Square/></button>}
    <small role="status">{error || ({idle:'',loading:'Preparing audio…',playing:'Playing',paused:'Paused'}[state])}</small></>
}
