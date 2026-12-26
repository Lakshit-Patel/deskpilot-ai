import test from 'node:test'
import assert from 'node:assert/strict'
import {Expired, healthy, login, send} from '../src/api.ts'

const signal = new AbortController().signal

test('login posts the demo contract and health does not send authorization', t=>{
  const calls = t.mock.method(globalThis,'fetch',async path=>Response.json(
    path==='/api/health'?{status:'ok'}:{token_type:'Bearer',access_token:'fixture'}
  ))
  return (async()=>{
    assert.equal(await login('E101','input',signal),'fixture')
    assert.equal(await healthy(signal),true)
    const [auth,probe] = calls.mock.calls
    assert.equal(auth.arguments[0],'/api/demo/token')
    assert.deepEqual(JSON.parse(auth.arguments[1].body),{employee_code:'E101',demo_password:'input'})
    assert.equal(probe.arguments[1].headers.Authorization,undefined)
  })()
})

test('preview sends one request and confirmation uses the server reference', async t=>{
  const confirmation = 'a'.repeat(32)
  const preview = {answer:'Preview?',route:'create',status:'confirmation_required',confirmation,citations:[]}
  const calls = t.mock.method(globalThis,'fetch',async()=>Response.json(preview))
  const result = await send('fixture',signal,'Open ticket: keyboard')
  assert.equal(calls.mock.calls.length,1)
  await send('fixture',signal,'approved',result.confirmation)
  const [path,options] = calls.mock.calls[1].arguments
  assert.equal(path,'/api/chat')
  assert.equal(options.headers.Authorization,'Bearer fixture')
  assert.deepEqual(JSON.parse(options.body),{message:'CONFIRM',confirmation})
})

test('rejects malformed replies and distinguishes expiry', async t=>{
  const responses = [Response.json({answer:'incomplete'}),new Response(null,{status:401})]
  t.mock.method(globalThis,'fetch',async()=>responses.shift())
  await assert.rejects(send('fixture',signal,'hello'),/Unexpected/)
  await assert.rejects(send('fixture',signal,'hello'),Expired)
})

test('aborting a session cancels the outstanding chat fetch', async t=>{
  const session = new AbortController()
  t.mock.method(globalThis,'fetch',(_url,{signal})=>new Promise((_,reject)=>{
    signal.addEventListener('abort',()=>reject(signal.reason))
  }))
  const pending = send('fixture',session.signal,'hello')
  session.abort()
  await assert.rejects(pending,{name:'AbortError'})
})
