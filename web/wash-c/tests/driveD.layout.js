// Optional local layout check. Render only the real Vue controls on about:blank.
// No Vite, WebGPU, server or external HTTP. Never reuse an installed user's profile.
import { readFileSync, readdirSync, mkdirSync, realpathSync, writeFileSync, existsSync } from 'node:fs'
import { dirname, resolve, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { strict as assert } from 'node:assert'
import { parse, compileScript } from 'vue/compiler-sfc'
import { chromium } from 'playwright-core'

const site=resolve(dirname(fileURLToPath(import.meta.url)),'..')
const cache=resolve(site,'../../.cache/driveD/03')
const work=join(cache,'tmp')
assert.equal(process.env.TEMP?.toLowerCase(),work.toLowerCase(),'Use the Drive D TEMP path')
mkdirSync(work,{recursive:true})
assert.equal(realpathSync(work).toLowerCase(),work.toLowerCase())
const edge=['ProgramFiles(x86)','ProgramFiles'].map(k=>join(process.env[k] || '', 'Microsoft/Edge/Application/msedge.exe')).find(existsSync)
assert(edge,'No installed Edge')
const load=file=>readFileSync(join(site,file),'utf8')
const modules={},src=file=>load('src/'+file)
const logo='data:image/svg+xml;base64,'+Buffer.from(load('public/mark.svg')).toString('base64')
const css=Array.from(src('main.js').matchAll(/import '\.\/([^']+\.css)'/g),m=>src(m[1])).join('\n')
for(const file of readdirSync(join(site,'src'))){
  if (!/\.(js|vue)$/.test(file) || ['main.js','studio.js'].includes(file))continue
  let code=src(file)
  if(file.endsWith('.vue')){
    const {descriptor}=parse(code.replace('src="/mark.svg"','src="'+logo+'"'),{filename:file})
    code=compileScript(descriptor,{id:'drive-layout',inlineTemplate:true}).content
  }
  if (file==='renderers.js'){
    code=code.slice(0,code.indexOf('export async function resolveBuild'))+
      'export async function resolveBuild(){return {loaderUrl:"fixture",buildId:"layout"}}\n'+
      'export async function loadFactory(){return window.fixtureFactory}\n'+
      code.slice(code.indexOf('export function apiName'))
  }
  modules['fixture/'+file]=code.replace(/(['"])\.\/([\w.-]+\.(vue|js))\1/g,"'fixture/$2'")
    .replace(/(?:window\.)?location\.search/g,'window.fixtureQuery')
}
modules.vue=load('../node_modules/vue/dist/vue.runtime.esm-browser.prod.js')
const lucide=load('../node_modules/lucide-vue-next/dist/umd/lucide-vue-next.min.js')
const browser=await chromium.launch({
  executablePath:edge,headless:true,chromiumSandbox:true,
  args:['--disable-gpu','--disable-webgpu','--disable-software-rasterizer','--disable-background-networking',
    '--disable-crash-reporter','--disable-breakpad','--disable-component-update','--disable-sync',
    '--disable-extensions','--no-first-run','--no-default-browser-check','--host-resolver-rules=MAP * ~NOTFOUND',
    '--renderer-process-limit=1','--js-flags=--single-threaded'],
})
try{
  const context=await browser.newContext({offline:true,locale:'zh-CN',deviceScaleFactor:1})
  const page=await context.newPage()
  const requests=[],errors=[]
  page.setDefaultTimeout(4000)
  await context.route(/^https?:/,r=>{requests.push(r.request().resourceType());return r.abort()})
  page.on('pageerror',e=>errors.push(e.message))
  page.on('console',e=>{if(e.type()==='error')errors.push(e.text().slice(0,200))})
  await page.setContent('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><body><div id="app"></div></body></html>')
  await page.addStyleTag({content:css+'\n.viewport:before{position:absolute;inset:48% 0 auto;text-align:center;color:var(--muted);content:"离线布局检查 · 未加载三维场景"}'})
  await page.evaluate(async ({modules,lucide})=>{
    const blob=data=>URL.createObjectURL(new Blob([data],{type:'text/javascript'}))
    const imports=Object.fromEntries(Object.entries(modules).map(([name,code])=>[name,blob(code)]))
    window.vue=await import(imports.vue)
    const iconScript=document.createElement('script')
    iconScript.text=lucide
    document.head.append(iconScript)
    const names=Object.keys(window.LucideVueNext).filter(x=>/^[A-Z]\w*$/.test(x))
    imports['lucide-vue-next']=blob('export const {'+names.join(',')+'}=window.LucideVueNext')
    const map=document.createElement('script')
    map.type='importmap'
    map.text=JSON.stringify({imports})
    document.head.append(map)
    window.fixtureQuery='?scene=station&view=drive&tour=0&renderer=webgpu&quality=cinema&light=gold'
    window.EventSource=undefined
    window.sent=[]
    window.writes=[]
    window.fetch=async(path,init={})=>{
      if(init.method==='POST')window.writes.push(path)
      const id=String(path).split('vehicleId=')[1]
      if(path!=='/api/adapter' && !path.startsWith('/api/state?'))throw new Error('Unexpected fixture API')
      return {ok:true,json:async()=>id ? {vehicleId:id,engine:true,speed:0,leftDoor:false,rightDoor:false,
        seq:1,source:'sim',online:true,headlight:true,night:false,temperature:23,battery:86,view:'orbit'}:
        {mode:'sim',replay:null,ingestAuth:'disabled'}}
    }
    window.fixtureFactory=async(canvas)=>{
      let n=0,id='CAR_002'
      const emit=(name,v={})=>window.dispatchEvent(new CustomEvent(name,{detail:{...v,canvasId:canvas.id}}))
      window.report=patch=>emit('car-drive-d',{vehicleId:id,mode:'manual',active:true,paused:false,
        frameCount:++n,patrol:false,reason:'',prompt:'',phase:'',progress:0,laps:0,distance:317,speed:0,dx:0,dz:-317,
        canInteract:false,cars:['CAR_001','CAR_002','CAR_003'].map((vehicleId,i)=>({vehicleId,x:i,z:-25,
          yaw:180,steer:0,metres:12,speed:0,wheelDegrees:0,patrol:false,laps:0,phase:''})),...patch})
      emit('car-ready')
      emit('car-metrics',{api:'WebGPU',fps:0})
      return {Module:{setCanvasSize(){}},SendMessage(_,name,json){
        if(name!=='SetDriveD')return
        const cmd=JSON.parse(json)
        window.sent.push(cmd)
        id=cmd.vehicleId
        if(cmd.op==='select')window.report({})
      }}
    }
    const {default:App}=await import('fixture/App.vue')
    window.vue.createApp(App).mount('#app')
  },{modules,lucide})
  assert.equal(page.url(),'about:blank')
  await page.locator('[data-drive-ready=true]').waitFor()
  const records=[]
  const sizes=[[1920,1080],[1366,768],[1024,768],[768,1024],[390,844],[360,740],[320,640]]
  for (const state of ['manual','ready','job']) {
    for(const [width,height] of sizes){
      await page.setViewportSize({width,height})
      await page.evaluate(state=>window.report(state==='ready' ? {canInteract:true,distance:0,prompt:'repair',dx:0,dz:0} :
        state==='job' ? {mode:'repair',phase:'turn',progress:.61,distance:0} : {}),state)
      const record=await page.evaluate(async state=>{
        await document.fonts.ready
        await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))
        const rect=q=>document.querySelector(q).getBoundingClientRect()
        const bar=rect('#drive-console'),view=rect('.stage-screen'),parent=rect('.stage')
        const probes=['#drive-status','#drive-nav','#drive-toggle','#drive-patrol',
          ...(state==='job'?['#drive-pause','#drive-exit','#drive-progress']:['#drive-interact','#drive-w','#drive-brake'])]
        const clipped=[]
        const speed=rect('#drive-hud')
        if(!speed.width || !speed.height || speed.top<view.top || speed.right>view.right ||
            speed.bottom>view.bottom || speed.left<view.left)clipped.push('#drive-hud')
        for(const q of probes){
          const b=rect(q)
          if(!b.width || !b.height || b.left<parent.left-1 || b.top<view.bottom-1 ||
             b.right>parent.right+1 || b.bottom>parent.bottom+1 || b.bottom>innerHeight+1)clipped.push(q)
        }
        const parts=[...document.querySelector('#drive-console').children].map(e=>e.getBoundingClientRect())
        const overlap=parts.some((r,i)=>parts.slice(i+1).some(p=>Math.min(p.right,r.right)-Math.max(r.left,p.left)>.5&&
          Math.min(p.bottom,r.bottom)-Math.max(p.top,r.top)>.5))
        return {state,width:innerWidth,height:innerHeight,canvasHeight:Math.round(view.height),
          barBottom:Math.round(bar.bottom),overflow:document.documentElement.scrollWidth-innerWidth,
          overlap,clipped}
      },state)
      records.push(record)
      if([1920,1366,390].includes(width))await page.screenshot({path:join(cache,'layout-'+state+'-'+width+'.png')})
    }
  }
  await page.setViewportSize({width:1366,height:768})
  await page.evaluate(()=>window.report({}))
  await page.locator('#vehicle-CAR_001').click()
  await page.locator('[data-drive-vehicle=CAR_001]').waitFor()
  await page.keyboard.down('w')
  await page.keyboard.down('a')
  await page.waitForTimeout(210)
  await page.evaluate(()=>window.dispatchEvent(new Event('blur')))
  await page.keyboard.up('a')
  await page.keyboard.up('w')
  await page.locator('.vehicle .select').click()
  await page.locator('[data-vehicle="CAR_002"]').click()
  await page.locator('[data-drive-vehicle=CAR_002]').waitFor()
  await page.evaluate(()=>window.report({canInteract:true,distance:0,dx:0,dz:0,prompt:'repair'}))
  await page.keyboard.press('f')
  await page.evaluate(()=>window.report({mode:'repair',phase:'turn',progress:.61,distance:0}))
  await page.locator('#drive-pause').click()
  await page.evaluate(()=>window.report({mode:'repair',phase:'turn',paused:true,progress:.61,distance:0}))
  await page.locator('#drive-exit').click()
  const cmds=await page.evaluate(()=>({sent:window.sent,writes:window.writes}))
  const evidence={records,errors,requests,commands:cmds}
  writeFileSync(join(cache,'layout.json'),JSON.stringify(evidence,null,2))
  console.table(records)
  assert.deepEqual(errors,[])
  assert.deepEqual(requests,[])
  assert.deepEqual(cmds.writes,[])
  assert.deepEqual(cmds.sent.filter(c=>c.op==='select').map(c=>c.vehicleId),['CAR_002','CAR_001','CAR_002'])
  assert(cmds.sent.filter(c=>c.op==='keys'&&c.w&&c.a).length>=2)
  assert(cmds.sent.some(c=>c.op==='stop'&&c.vehicleId==='CAR_001'))
  assert.deepEqual(cmds.sent.slice(-3).map(c=>c.op),['interact','pause','exit'])
  assert(records.every(r=>!r.overflow&&!r.overlap&&!r.clipped.length))
}finally{
  await browser.close()
}
