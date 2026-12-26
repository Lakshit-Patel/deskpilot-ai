import test from 'node:test'
import assert from 'node:assert/strict'
import {Expired, send, speak, transcribe} from '../src/api.ts'

const signal = new AbortController().signal

test('dictation sends multipart audio only, even for CONFIRM, until explicit submission', async t=>{
  const calls = t.mock.method(globalThis,'fetch',async path=>path.endsWith('/transcribe')
    ? Response.json({transcript:'CONFIRM'})
    : Response.json({route:'security',status:'refused',answer:'Denied',citations:[]}))
  const draft = await transcribe('fixture',signal,new Blob(['input'],{type:'audio/webm'}))
  assert.equal(draft,'CONFIRM')
  assert.equal(calls.mock.calls.length,1)
  const [path,options] = calls.mock.calls[0].arguments
  assert.equal(path,'/api/voice/transcribe')
  assert.equal(options.headers.Authorization,'Bearer fixture')
  assert.equal(options.headers['Content-Type'],undefined)
  assert.deepEqual([...options.body.keys()],['audio'])
  assert.equal(options.body.get('audio').type,'audio/webm')
  await send('fixture',signal,draft)
  assert.deepEqual(JSON.parse(calls.mock.calls[1].arguments[1].body),{message:'CONFIRM'})
})

test('playback posts an opaque reference and accepts MP3 only', async t=>{
  const reference = 'b'.repeat(32)
  const queue = [new Response('ID3',{headers:{'Content-Type':'audio/mpeg'}}),
    Response.json({text:'bad'}),new Response(null,{status:401})]
  const calls = t.mock.method(globalThis,'fetch',async()=>queue.shift())
  assert.equal((await speak('fixture',signal,reference)).type,'audio/mpeg')
  const [path,options] = calls.mock.calls[0].arguments
  assert.equal(path,'/api/voice/speak')
  assert.deepEqual(JSON.parse(options.body),{reference})
  assert.equal(options.headers.Authorization,'Bearer fixture')
  await assert.rejects(speak('fixture',signal,reference),/Unexpected/)
  await assert.rejects(speak('fixture',signal,reference),Expired)
})

test('ending the session aborts both voice requests', async t=>{
  t.mock.method(globalThis,'fetch',(_url,{signal})=>new Promise((_,reject)=>{
    signal.addEventListener('abort',()=>reject(signal.reason))
  }))
  const session = new AbortController()
  const requests = [speak('fixture',session.signal,'a'.repeat(32)),
    transcribe('fixture',session.signal,new Blob(['audio']))]
  session.abort()
  await Promise.all(requests.map(p=>assert.rejects(p,{name:'AbortError'})))
})
