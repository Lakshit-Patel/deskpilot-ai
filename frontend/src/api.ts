export type Citation = Record<'policy_id'|'section'|'title'|'source'|'chunk_id', string>
const routes = ['policy','leave','assets','status','create','outside','security','error'] as const
const statuses = ['ok','refused','confirmation_required','error'] as const
export interface Reply {
  speech_ref?: string | null
  answer: string
  route: typeof routes[number]
  status: typeof statuses[number]
  citations: Citation[]
  confirmation?: string | null
}

export class Expired extends Error {}
export class PlaybackExpired extends Error {}

function object(x: unknown): x is Record<string,unknown> {
  return !!x && typeof x === 'object' && !Array.isArray(x)
}

function citation(x: unknown): x is Citation {
  return object(x) && ['policy_id','section','title','source','chunk_id'].every(k => typeof x[k] === 'string')
}

function valid(x: unknown): x is Reply {
  return object(x) && typeof x.answer === 'string' && !!x.answer.trim()
    && (x.speech_ref == null || (x.status === 'ok' && typeof x.speech_ref === 'string' && /^[a-f0-9]{32}$/.test(x.speech_ref)))
    && routes.some(r => r === x.route) && statuses.some(s => s === x.status)
    && Array.isArray(x.citations) && x.citations.every(citation)
    && (x.status === 'confirmation_required'
      ? x.route === 'create' && typeof x.confirmation === 'string' && /^[a-f0-9]{32}$/.test(x.confirmation)
      : x.confirmation == null)
}

const malformed = 'Unexpected service response.'
async function request(path: string, session: AbortSignal, body?: object, token?: string): Promise<unknown> {
  const timeout = AbortSignal.timeout(body ? 75000 : 5000)
  const signal = AbortSignal.any([session, timeout])
  try {
    const response = await fetch('/api/' + path, {
      method: body ? 'POST' : 'GET', signal, cache:'no-store', redirect:'error',
      headers: { ...(!(body instanceof FormData) && {'Content-Type':'application/json'}),
        ...(token && {Authorization:'Bearer ' + token})},
      body: body instanceof FormData ? body : JSON.stringify(body),
    })
    if (response.status === 401 && token) throw new Expired()
    if (response.status === 404 && path==='voice/speak')
      throw new PlaybackExpired('Playback expired or unavailable. The text is still here.')
    if (!response.ok) {
      const errors: Record<number,string> = {
        401:'Check your employee code and demo password.',
        404:'Endpoint unavailable. Check the API and demo configuration.',
        413:path==='voice/transcribe'?'Recording exceeds 10 MB or 60 seconds.':'Request too large.',
        415:'Unsupported audio format.',
        422:path==='voice/transcribe'?'No clear speech detected. Try recording again.':'Invalid request. Check your input.',
        429:'Voice is busy. Try again shortly.',
        504:'Transcription timed out. Try a shorter recording.',
        503:'Service unavailable. Please try again later.',
      }
      throw new Error(errors[response.status] ?? 'Request failed. Check the API connection.')
    }
    if (path==='voice/speak') {
      const audio = await response.blob()
      if (!audio.size || audio.type !== 'audio/mpeg') throw new Error(malformed)
      return audio
    }
    return await response.json()
  } catch (error) {
    if (timeout.aborted) throw new Error('Request timed out.', {cause:error})
    if (error instanceof SyntaxError) throw new Error(malformed, {cause:error})
    if (error instanceof TypeError) throw new Error('Could not connect to DeskPilot.', {cause:error})
    throw error
  }
}

export async function login(employee_code:string, demo_password:string, signal:AbortSignal) {
  const data = await request('demo/token', signal, {employee_code,demo_password})
  if (!object(data) || data.token_type !== 'Bearer' || typeof data.access_token !== 'string' || !data.access_token)
    throw new Error(malformed)
  return data.access_token
}

export async function healthy(signal:AbortSignal) {
  const data = await request('health',signal)
  return object(data) && data.status === 'ok'
}

export async function transcribe(token:string, signal:AbortSignal, audio:Blob) {
  const form = new FormData()
  form.append('audio',audio,'recording')
  const data = await request('voice/transcribe',signal,form,token)
  if (!object(data) || typeof data.transcript !== 'string' || !data.transcript.trim()) throw new Error(malformed)
  return data.transcript
}

export async function speak(token:string, signal:AbortSignal, reference:string) {
  const data = await request('voice/speak',signal,{reference},token)
  if (!(data instanceof Blob)) throw new Error(malformed)
  return data
}

export async function send(token:string, signal:AbortSignal, message:string, confirmation?:string) {
  const data = await request('chat',signal, confirmation ? {message:'CONFIRM',confirmation} : {message},token)
  if (!valid(data)) throw new Error(malformed)
  return data
}
