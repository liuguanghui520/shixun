// Held controls are local to one canvas and one vehicle. Never queue an action for a later owner.
const axes = new Set(['KeyW','KeyA','KeyS','KeyD','Space'])
const codeOf = e => e.code || (e.key === ' ' ? 'Space' : 'Key' + e.key?.toUpperCase())
const textInput = target => !!(target?.isContentEditable ||
  target?.closest?.('input,select,textarea,[contenteditable="true"],[role="textbox"],[role="slider"]'))

export function driveAxes(held) {
  return {
    w:held.has('KeyW'), a:held.has('KeyA'), s:held.has('KeyS'), d:held.has('KeyD'), brake:held.has('Space')
  }
}

export function createDriveKeys({ canMove, canUse, canExit, input, use, exit, lost, change }) {
  const sources = new Map()
  const actions = new Set()
  const state = () => new Set(sources.values())
  function publish() {
    const held = state()
    change(held)
    input(driveAxes(held))
  }
  function clear() {
    actions.clear()
    if (!sources.size) return
    sources.clear()
    change(new Set())
  }
  function cancel() {
    clear()
    lost()
  }
  function press(source, code) {
    if (!canMove() || !axes.has(code) || sources.has(source)) return false
    sources.set(source, code)
    publish()
    return true
  }
  function release(source) {
    if (!sources.delete(source)) return false
    publish()
    return true
  }
  function absorb(e) {
    e.preventDefault()
    e.stopImmediatePropagation()
  }
  function down(e) {
    if (e.defaultPrevented || e.isComposing || e.altKey || e.ctrlKey || e.metaKey ||
        textInput(e.target) || document.hidden) return
    const code = codeOf(e)
    if (code === 'KeyF' || code === 'KeyX') {
      if (!(code === 'KeyF' ? canUse() : canExit())) return
      absorb(e)
      if (e.repeat || actions.has(code)) return
      actions.add(code)
      if (code === 'KeyF') use()
      else exit()
    } else if (axes.has(code) && canMove()) {
      absorb(e)
      if (!e.repeat) press(code,code)
    }
  }
  function up(e) {
    // Focus can move to a form control while a driving key is held.
    if (actions.delete(codeOf(e)) || release(codeOf(e))) absorb(e)
  }
  function visibility() { if (document.hidden) cancel() }
  function focus(e) { if (textInput(e.target)) cancel() }
  // Capture also receives blur from a focused canvas or a headlight button
  // disabled during its POST. Only a window blur means the app lost focus.
  function blur(e) { if (e.target === e.currentTarget) cancel() }
  function bind() {
    const listeners = [
      [window,'keydown',down], [window,'keyup',up], [window,'blur',blur],
      [window,'pagehide',cancel], [document,'visibilitychange',visibility], [document,'focusin',focus]
    ]
    for (const [el,key,fn] of listeners) el.addEventListener?.(key,fn,true)
    return () => {
      for (const [el,key,fn] of listeners) el.removeEventListener?.(key,fn,true)
      clear()
    }
  }
  return { bind, down, up, press, release, cancel, clear, state }
}
