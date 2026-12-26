export async function acquireMic(signal:AbortSignal, permission:Promise<MediaStream>) {
  const stream = await permission
  const release = ()=>stream.getTracks().forEach(track=>track.stop())
  if(signal.aborted) {
    release()
    return
  }
  signal.addEventListener('abort',release,{once:true})
  return stream
}

export function attachPlayback(signal:AbortSignal, audio:HTMLAudioElement, blob:Blob) {
  if(signal.aborted) return
  const url = URL.createObjectURL(blob)
  signal.addEventListener('abort',()=>{
    audio.onended = audio.onerror = null
    try {
      audio.pause()
      audio.removeAttribute('src')
      audio.load()
    } finally {
      URL.revokeObjectURL(url)
    }
  },{once:true})
  audio.src = url
}

export function submissionGuard() {
  let last:{text:string;chat:number;at:number}|undefined
  return (text:string,chat:number,at=performance.now())=>{
    if(last?.chat===chat && last.text===text && at-last.at<700) return false
    last={text,chat,at}
    return true
  }
}
