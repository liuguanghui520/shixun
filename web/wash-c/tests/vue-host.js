import { readFileSync } from 'node:fs'
import { registerHooks } from 'node:module'
import { createRenderer } from 'vue'
import { parse, compileScript } from 'vue/compiler-sfc'

// Exercise the real SFC template bindings under Node without a browser or GPU.
export async function createConsole() {
  const hooks = registerHooks({
    load(url, context, next) {
      if (!url.endsWith('.vue')) return next(url, context)
      const {descriptor}=parse(readFileSync(new URL(url),'utf8'),{filename:url})
      const script=compileScript(descriptor,{id:'car-field-test',inlineTemplate:true})
      return {shortCircuit:true,format:'module',source:script.content}
    }
  })
  let App
  try { App=(await import('../src/App.vue')).default } finally { hooks.deregister() }
  function element(tag,text='') {
    return { __v_skip:true,tag,text,style:{},props:{},children:[],focus(){},
      replaceChildren(c){c.parentElement=this;c.isConnected=true} }
  }
  function remove(el) {
    const list=el.parent?.children
    if (list && list.includes(el)) list.splice(list.indexOf(el),1)
  }
  function insert(el,parent,anchor) {
    remove(el)
    el.parent=parent
    const i=parent.children.indexOf(anchor)
    parent.children.splice(i===-1?parent.children.length:i,0,el)
  }
  const body=element('body')
  const renderer=createRenderer({
    querySelector:name=>name==='body'?body:null,
    createElement:tag=>element(tag), createText:s=>element('text',s),createComment:s=>element('comment',s),
    insert, remove, patchProp(el,key,old,value){el.props[key]=value},
    parentNode:el=>el.parent, nextSibling:el=>el.parent?.children[el.parent.children.indexOf(el)+1],
    setText(el,text){el.text=text},setElementText(el,text){el.text=text;el.children=[]},
    insertStaticContent(content,parent,anchor){
      const el=element('static',content)
      insert(el,parent,anchor)
      return [el,el]
    }
  })
  const root=element('root')
  function find(predicate, el=root) {
    if (predicate(el)) return el
    for (const c of el.children) {
      const match=find(predicate,c)
      if (match) return match
    }
  }
  const text=el=>el.text+el.children.map(text).join('')
  const byId=id=>find(el=>el.props.id===id)
  return {app:renderer.createApp(App),root,find,byId,text}
}
