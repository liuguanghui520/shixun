import test from 'node:test'
import assert from 'node:assert/strict'
import { verifyCapture, captureName } from '../src/presentation.js'

const example = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=', 'base64')
test('accept only original-size PNG data from the capture event', async()=>{
  const blob = new Blob([example],{type:'image/png'})
  const detail = {width:1,height:1,blob}
  assert.equal(await verifyCapture(detail,detail),blob)
  for (const invalid of [null,{}, {blob:null}, {blob:new Blob([example],{type:'text/plain'})},
    {blob:new Blob([new Uint8Array(40)],{type:'image/png'})}, {width:20,height:1,blob}])
    await assert.rejects(verifyCapture(invalid,detail))
  await assert.rejects(verifyCapture(detail,{width:2,height:1}))
})
test('download names use the local date, known vehicle ID and exact pixel dimensions',()=>{
  const stamp = new Date(2026,11,17,23,9,6,12)
  const size = {width:1680,height:1125}
  assert.equal(captureName('CAR_003',size,stamp),'CAR_003_20261217_230906012_1680x1125.png')
  assert.equal(captureName('../',size,stamp),'Car_20261217_230906012_1680x1125.png')
})
