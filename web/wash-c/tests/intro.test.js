import assert from 'node:assert/strict'
import { getEventListeners } from 'node:events'
import { readFileSync } from 'node:fs'
import { registerHooks } from 'node:module'
import test from 'node:test'
import { createRenderer, h, nextTick, reactive } from 'vue'
import { compileScript, compileStyle, parse } from 'vue/compiler-sfc'
import { autoplay, saveAutoplay } from '../src/intro.js'

const route = '?scene=autumn&tour=1'
const key = 'car.cinema.autoplay.v1'

function replaceGlobal(t, name, descriptor) {
  const old = Object.getOwnPropertyDescriptor(globalThis, name)
  Object.defineProperty(globalThis, name, { configurable: true, ...descriptor })
  t.after(() => {
    if (old) Object.defineProperty(globalThis, name, old)
    else delete globalThis[name]
  })
}

test('only autumn tours are eligible, including when an override is present', () => {
  const neverRead = { getItem() { assert.fail('unexpected storage read') } }
  for (const query of ['', '?tour=1', '?scene=autumn', '?scene=autumn&tour=0',
    '?scene=studio&tour=1', '?scene=field&tour=1', route + '&still=3', route + '&still',
    route + '&present=1', route + '&intro=0']) {
    assert.equal(autoplay(query, neverRead), false, query)
    assert.equal(autoplay(query + '&intro=1', neverRead), false, query)
  }
  assert.equal(autoplay(route + '&intro=1&intro=0', neverRead), false)
  assert.equal(autoplay(route + '&present=0&renderer=webgpu', null), true)
})

test('per-visit overrides do not mutate saved preferences or contact the vehicle', t => {
  const requests = []
  replaceGlobal(t, 'fetch', { value: (...args) => requests.push(args) })
  replaceGlobal(t, 'EventSource', { value: class { constructor(url) { requests.push(url) } } })
  const items = new Map()
  const storage = {
    getItem: k => items.get(k) ?? null,
    setItem: (k, value) => items.set(k, value)
  }
  assert.equal(autoplay(route, storage), true)
  assert.equal(items.size, 0)
  assert.equal(saveAutoplay(storage, false), true)
  assert.equal(autoplay(route, storage), false)
  assert.equal(autoplay(route + '&intro=1', storage), true)
  assert.equal(autoplay(route + '&intro=unexpected', storage), false)
  assert.deepEqual([...items], [[key, '0']])
  assert.equal(saveAutoplay(storage, true), true)
  assert.equal(autoplay(new URLSearchParams(route), storage), true)
  assert.equal(autoplay(route + '&intro=0', storage), false)
  assert.deepEqual([...items], [[key, '1']])
  assert.deepEqual(requests, [])
})

test('missing, malformed, inaccessible or full storage safely falls back', t => {
  const denied = () => { throw new Error('blocked') }
  replaceGlobal(t, 'localStorage', { get: denied })
  for (const storage of [undefined, null, {}, { getItem: denied, setItem: denied }]) {
    assert.equal(autoplay(route, storage), true)
    assert.equal(autoplay(route + '&intro=0', storage), false)
    assert.equal(saveAutoplay(storage, false), false)
  }
  assert.equal(autoplay(route, { getItem: () => 'false' }), false)
  assert.equal(autoplay(route, { getItem: () => 'malformed' }), true)
  assert.equal(saveAutoplay({ setItem: denied }, '0'), false)
})

// Render just the SFC in memory, with a separate teleport target for the skip button.
async function component() {
  const url = new URL('../src/Opening.vue', import.meta.url)
  const { descriptor, errors } = parse(readFileSync(url, 'utf8'), { filename: url.href })
  assert.deepEqual(errors, [])
  const id = 'data-v-intro'
  const css = descriptor.styles[0]
  assert.ok(css.scoped)
  assert.deepEqual(compileStyle({ id, filename: url.href, source: css.content, scoped: true }).errors, [])
  const { content } = compileScript(descriptor, { id, inlineTemplate: true })
  const hooks = registerHooks({
    load(path, context, next) {
      return path === url.href
        ? { format: 'module', shortCircuit: true, source: content }
        : next(path, context)
    }
  })
  try { return (await import(url.href)).default }
  finally { hooks.deregister() }
}

function host() {
  const el = tag => ({ tag, props: {}, children: [] })
  const root = el('app'), body = el('body')
  function remove(node) {
    const children = node.parent?.children
    if (children?.includes(node)) children.splice(children.indexOf(node), 1)
  }
  const renderer = createRenderer({
    createElement: el, createText: el, createComment: el, remove,
    setText() {}, setElementText() {},
    querySelector: selector => selector === 'body' ? body : null,
    insert(node, parent, before) {
      remove(node)
      node.parent = parent
      const i = parent.children.indexOf(before)
      parent.children.splice(i < 0 ? parent.children.length : i, 0, node)
    },
    patchProp(node, key, old, value) { node.props[key] = value },
    parentNode: node => node.parent,
    nextSibling: node => node.parent?.children[node.parent.children.indexOf(node) + 1]
  })
  function find(test, node) {
    if (test(node.props)) return node.props
    for (const child of node.children) {
      const result = find(test, child)
      if (result) return result
    }
  }
  return { root, renderer, local: id => find(p => p.id === id, root),
    skip: () => find(p => p.id === 'intro-skip', body),
    arc: () => find(p => p.class === 'arc', body) }
}

test('controls emit only UI intents, stay visible during loading, wake on input and clean up', async t => {
  const Opening = await component()
  const { renderer, root, local, skip, arc } = host()
  const events = new EventTarget()
  replaceGlobal(t, 'window', { value: events })
  const requests = []
  replaceGlobal(t, 'fetch', { value: (...args) => requests.push(args) })
  t.mock.timers.enable({ apis: ['setTimeout'] })
  const props = reactive({ active: false, pending: false, compact: true, allowed: false,
    time: 0, autoplay: true })
  const intents = []
  const app = renderer.createApp(() => h(Opening, {
    ...props, onSkip: () => intents.push('skip'), onPlay: () => intents.push('play'),
    onAutoplay: enabled => intents.push(enabled)
  }))
  const click = button => button.onClick({ stopPropagation() {} })
  const advance = async ms => { t.mock.timers.tick(ms); await nextTick() }
  app.mount(root)
  assert.ok(local('intro-replay').disabled)
  assert.equal(local('intro-auto')['aria-checked'], true)
  click(local('intro-auto'))
  assert.equal(props.autoplay, true)
  props.allowed = true
  props.autoplay = false
  await nextTick()
  assert.equal(local('intro-replay').disabled, false)
  click(local('intro-replay'))
  click(local('intro-auto'))
  assert.deepEqual(intents, [false, 'play', true])
  props.pending = true
  await nextTick()
  assert.equal(local('intro-replay'), undefined)
  assert.equal(local('intro-auto'), undefined)
  assert.equal(skip()['aria-keyshortcuts'], 'Escape')
  await advance(4000)
  assert.doesNotMatch(skip().class, /idle/)
  click(skip())
  assert.equal(intents.at(-1), 'skip')
  props.active = true
  props.pending = false
  props.time = 5.6
  await nextTick()
  assert.equal(arc()['stroke-dashoffset'], 50)
  await advance(1399)
  assert.doesNotMatch(skip().class, /idle/)
  props.time = 8
  await advance(1)
  assert.ok(arc()['stroke-dashoffset'] > 0, 'track handover follows the studio shots')
  assert.match(skip().class, /idle/)
  for (const type of ['pointermove', 'touchstart', 'pointerdown']) {
    events.dispatchEvent(new Event(type))
    await nextTick()
    assert.doesNotMatch(skip().class, /idle/)
    await advance(1400)
    assert.match(skip().class, /idle/)
  }
  props.time = 20
  await nextTick()
  assert.equal(arc()['stroke-dashoffset'], 0)
  props.active = false
  await nextTick()
  assert.equal(skip(), undefined)
  assert.ok(local('intro-replay'))
  assert.equal(getEventListeners(events, 'pointermove').length, 0)
  props.active = true
  await nextTick()
  assert.doesNotMatch(skip().class, /idle/)
  app.unmount()
  for (const event of ['pointermove', 'pointerdown', 'touchstart']) {
    assert.equal(getEventListeners(events, event).length, 0)
  }
  await advance(1500)
  assert.equal(skip(), undefined)
  assert.deepEqual(requests, [])
})
