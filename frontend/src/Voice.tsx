import {useEffect, useRef, useState} from 'react'
import {LoaderCircle, Mic, Pause, Square, Volume2, X} from 'lucide-react'
import {Expired, speak, transcribe} from './api'

export type Voice = {token:string; expire:()=>void}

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
  useEffect(()=>()=>current.current?.abort(),[])

  function finish(message=''){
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
      const stream = await navigator.mediaDevices.getUserMedia({audio:true})
      if(signal.aborted) return release(stream)
      signal.addEventListener('abort',()=>release(stream))
      const recorder = new MediaRecorder(stream,{mimeType,audioBitsPerSecond:64000})
      const chunks:Blob[] = []
      let size = 0
      const began = performance.now()
      const timer = window.setInterval(()=>setSeconds(Math.min(60,Math.floor((performance.now()-began)/1000))),250)
      const limit = window.setTimeout(stop,59800)
      function cleanup(){
        clearInterval(timer)
        clearTimeout(limit)
        recorder.ondataavailable = null
        recorder.onstop = null
        recorder.onerror = null
        if(recorder.state==='recording') recorder.stop()
        release(stream)
      }
      signal.addEventListener('abort',cleanup)
      function stop(){
        if(recorder.state==='recording') recorder.stop()
        release(stream)
      }
      recorder.ondataavailable = e=>{
        size += e.data.size
        if(size > 10*1024*1024) return finish('Recording exceeds 10 MB.')
        chunks.push(e.data)
      }
      recorder.onerror = ()=>finish('Recording failed. Check your microphone.')
      recorder.onstop = async()=>{
        cleanup()
        if(signal.aborted) return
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
          <span role="status">{phase==='permission'?'Allow mic…':'Transcribing…'}</span>}
        <button aria-label="Cancel recording" title="Cancel recording" onClick={()=>finish()}><X/></button>
      </div>}
    {notice && <small role="status" className="voice-note">{notice}</small>}
  </>
}

export function Listen({token,expire,reference}:{reference:string} & Voice) {
  const [state,setState] = useState<'idle'|'loading'|'playing'|'paused'>('idle')
  const [error,setError] = useState('')
  const current = useRef<AbortController|null>(null)
  const player = useRef<HTMLAudioElement|null>(null)
  useEffect(()=>()=>current.current?.abort(),[])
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
    if(state==='loading') return stop()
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
      const url = URL.createObjectURL(blob)
      const audio = new Audio()
      player.current = audio
      signal.addEventListener('abort',()=>{
        audio.onended = audio.onerror = null
        audio.pause()
        audio.removeAttribute('src')
        audio.load()
        URL.revokeObjectURL(url)
      })
      audio.onended = ()=>stop()
      audio.onerror = ()=>stop('Playback unavailable.')
      audio.src = url
      await audio.play()
      if(!signal.aborted) setState('playing')
    } catch(err) {
      if(signal.aborted) return
      if(err instanceof Expired) return expire()
      stop(err instanceof Error && !(err instanceof DOMException) ? err.message : 'Playback unavailable.')
    }
  }
  const label = state==='playing'?'Pause':state==='loading'?'Cancel playback':state==='paused'?'Resume':'Listen'
  return <><button onClick={toggle} aria-label={label} title={state==='idle'?'Listen · Sends the answer to Microsoft Edge TTS':label}>
    {state==='loading'?<LoaderCircle className="animate-spin"/>:state==='playing'?<Pause/>:<Volume2/>}
  </button>
    {(state==='paused'||state==='playing') && <button aria-label="Stop playback" title="Stop playback" onClick={()=>stop()}><Square/></button>}
    <small role="status">{error}</small></>
}
