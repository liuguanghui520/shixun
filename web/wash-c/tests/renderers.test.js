import assert from 'node:assert/strict'
import test from 'node:test'
import { initialRenderer, fallback, acceptsEvent, parseManifest, apiName } from '../src/renderers.js'

test('default GPU ladder, explicit choices, and a strict GPU run', () => {
  for (const [search, target] of [['','webgpu'],['?renderer=webgpu','webgpu'],['?renderer=webgl','webgl'],
    ['?renderer=three','three'],['?renderer=constructor','webgpu']])
    assert.equal(initialRenderer(search),target)
  assert.equal(fallback('webgpu',true),null)
  assert.equal(fallback('webgpu',false),'webgl')
  assert.equal(fallback('webgl',false),'three')
  assert.equal(fallback('three',false),null)
})

test('G events require the exact canvas; only the old engine accepts untagged events',()=>{
  for (const event of [null, undefined, {}, {canvasId:''}, {canvasId:'old'}])
    assert.equal(acceptsEvent('webgpu','new',event),false)
  for(const engine of ['webgl','webgpu']){
    assert(acceptsEvent(engine,'new',{canvasId:'new'}))
    assert(!acceptsEvent(engine,'new',{canvasId:'old'}))
  }
  assert(acceptsEvent('webgl','new'))
  assert(acceptsEvent('webgl','new',{}))
})

test('honour manifest URLs, including revision suffixes, and require same-origin local builds',()=>{
  const origin='http://127.0.0.1:5204'
  const manifest={buildId:'G3',api:'WebGPU',loaderUrl:'/gpu/custom.loader.js?v=G3',
    dataUrl:origin+'/gpu/Game.data',frameworkUrl:'/gpu/Game.framework.js?hash=23',
    codeUrl:'/gpu/game.wasm',streamingAssetsUrl:'/unpacked/Assets'}
  const {api,...expected}=manifest
  assert.deepEqual(parseManifest(manifest,origin),expected)
  for (const patch of [{buildId:''},{api:'WebGL 2'},{codeUrl:null},{dataUrl:' '},
    {loaderUrl:'https://example.invalid/loader.js'},{loaderUrl:'javascript:void(0)'}])
    assert.throws(()=>parseManifest({...manifest,...patch},origin))
})

test('no API is shown until a recognised engine report arrives',()=>{
  for (const api of [null,'','unknown','WebGPU emulated',undefined])assert.equal(apiName(api),'')
  assert.equal(apiName('WebGPU'),'WebGPU')
  assert.equal(apiName('WebGL 2.0'),'WebGL 2')
})
