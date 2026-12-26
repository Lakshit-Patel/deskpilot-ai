import test from 'node:test'
import assert from 'node:assert/strict'
import {acquireMic, attachPlayback, submissionGuard} from '../src/session.ts'
import {PlaybackExpired, speak} from '../src/api.ts'

test('a permission grant after cancellation releases every track without activating the old session',async ()=>{
  const first = new AbortController()
  const second = new AbortController()
  const stops = []
  const device = name=>({getTracks:()=>[{stop:()=>stops.push(name)}]})
  const late = Promise.withResolvers()
  const result = acquireMic(first.signal,late.promise)
  first.abort()
  await acquireMic(second.signal,Promise.resolve(device('new')))
  late.resolve(device('old'))
  assert.equal(await result,undefined)
  assert.deepEqual(stops,['old'])
  second.abort()
  second.abort()
  assert.deepEqual(stops,['old','new'])
})

test('replacing playback and logging out detach the players and revoke exactly once',t=>{
  const urls = ['blob:one','blob:two']
  const cleanup = []
  t.mock.method(URL,'createObjectURL',()=>urls.shift())
  t.mock.method(URL,'revokeObjectURL',url=>cleanup.push(url))
  const audio = {pause(){},removeAttribute(){},load(){},src:''}
  const first = new AbortController()
  attachPlayback(first.signal,audio,new Blob())
  first.abort()
  const second = new AbortController()
  attachPlayback(second.signal,audio,new Blob())
  first.abort()
  second.abort()
  attachPlayback(second.signal,audio,new Blob())
  assert.deepEqual(cleanup,['blob:one','blob:two'])
  assert.equal(audio.onended,null)
})

test('expired audio is distinguishable from session expiry',async t=>{
  t.mock.method(globalThis,'fetch',async()=>new Response(null,{status:404}))
  await assert.rejects(speak('fixture',new AbortController().signal,'a'.repeat(32)),PlaybackExpired)
})

test('double clicks are suppressed without blocking follow-ups or another chat',()=>{
  const accept = submissionGuard()
  assert.equal(accept('My assets',1,0),true)
  assert.equal(accept('My assets',1,100),false)
  assert.equal(accept('My assets',1,701),true)
  assert.equal(accept('My assets',2,702),true)
  assert.equal(accept('My tickets',2,703),true)
})
