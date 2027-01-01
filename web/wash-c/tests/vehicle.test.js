import test from 'node:test'
import assert from 'node:assert/strict'
import { cars, preview, validField, validState } from '../src/vehicle.js'

test('preview states are local only and bound to one vehicle', () => {
  for(const car of cars) {
    const s=preview(car.id)
    assert.equal(s.online,false)
    assert.equal(s.source,'local')
    assert(validState(s,car.id))
    assert(!validState(s,'other'))
    assert(!validState({...s,seq:-1},car.id))
    assert(!validState({...s,headlight:'false'},car.id))
  }
})
test('command validation rejects unsupported views, fields and speeds', () => {
  for(const v of ['front','side','orbit','rear'])assert(validField('view',v))
  for(const v of ['constructor','top',null])assert(!validField('view',v))
  for(const n of [-1,121,1.3,'30',NaN])assert(!validField('speed',n))
  for(const n of [0,73,120])assert(validField('speed',n))
  assert(!validField('battery',true))
  assert(!validField('engine',1))
})
