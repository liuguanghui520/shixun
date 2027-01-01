import { ref, computed, watch, onScopeDispose } from 'vue'

export const cars = [
  { id: 'CAR_002', kind: 'pickup', number: '02', name: '双排皮卡', color: '#f6f7f9', tourSpeed: 36, steering: 22 },
  { id: 'CAR_001', kind: 'cleaner', number: '10', name: '镜面清洗车', color: '#f6f7f9', tourSpeed: 8, steering: 18 },
  { id: 'CAR_003', kind: 'observer', number: '07', name: '无人巡检车', color: '#f6f7f9', tourSpeed: 6, steering: 0 }
]
export const vehicleFor = id => cars.find(c => c.id === id)
export const views = { orbit: '环绕', front: '正面', side: '侧面', rear: '尾部' }
const switches = ['headlight', 'leftDoor', 'rightDoor', 'engine', 'night']
export function validField(k, v) {
  return switches.includes(k) ? typeof v === 'boolean'
    : k === 'speed' ? Number.isInteger(v) && v >= 0 && v <= 120
    : k === 'view' && Object.hasOwn(views, v)
}
export function validState(s, id) {
  return !!s && s.vehicleId === id && Number.isSafeInteger(s.seq) && s.seq >= 0 &&
    Number.isFinite(s.speed) && s.speed >= 0 && Number.isFinite(s.battery) &&
    Number.isFinite(s.temperature) && typeof s.online === 'boolean' && typeof s.source === 'string'
    && validField('view', s.view) && switches.every(k => validField(k, s[k]))
}
export function preview(id) {
  const i = cars.findIndex(c => c.id === id)
  return { vehicleId: id, seq: 0, speed: 0, battery: [86, 72, 94][i],
    temperature: 24 + i, headlight: true, leftDoor: false, rightDoor: false, engine: true,
    view: 'orbit', night: false, online: false, source: 'local' }
}

export function useVehicle(initialId) {
  const selected = ref(vehicleFor(initialId)?.id ?? 'CAR_002')
  const car = computed(() => vehicleFor(selected.value))
  const state = ref(preview(selected.value))
  const link = ref('connecting'), pending = ref(''), notice = ref('')
  let notifyTimer, post, guardedSource
  function notify(message) {
    clearTimeout(notifyTimer)
    notice.value = message
    notifyTimer = setTimeout(() => notice.value = '', 3500)
  }
  onScopeDispose(() => clearTimeout(notifyTimer))
  watch(selected, (id, _, clean) => {
    const query = '?vehicleId=' + encodeURIComponent(id)
    let stream, timer, lastSeq = -1, stopped = false, inFlight = false, nextStream = 0
    const abort = new AbortController()
    clean(() => {
      stopped = true
      clearTimeout(timer)
      stream?.close()
      abort.abort()
    })
    pending.value = notice.value = ''
    state.value = preview(id)
    link.value = 'connecting'
    function accept(data, channel) {
      if (stopped || !validState(data, id)) return false
      if (data.seq < lastSeq) return true
      lastSeq = data.seq
      guardedSource = ['sim','local'].includes(data.source) ? null : data.source
      state.value = data
      if (channel) link.value = channel
      return true
    }
    async function request(url, options) {
      const response = await fetch(url, { ...options, cache: 'no-store', mode:'same-origin', redirect:'error',
        signal: AbortSignal.any([abort.signal, AbortSignal.timeout(4200)]) })
      const json = await response.json()
      if (!response.ok || json.error) throw new Error(json.error || '服务返回 ' + response.status)
      if (!validState(json, id)) throw new Error('状态格式无效')
      return json
    }
    function subscribe() {
      if (stopped || stream || !window.EventSource || Date.now() < nextStream) return
      const s = new EventSource('/api/events' + query)
      stream = s
      s.onmessage = ev => {
        if (s !== stream) return
        try {
          if (accept(JSON.parse(ev.data), 'sse')) return
        } catch { /* Use the HTTP snapshot for malformed events. */ }
        s.onerror()
      }
      s.onerror = () => {
        if (s !== stream) return
        s.close()
        stream = null
        nextStream = Date.now() + 12000
        if (link.value === 'sse') link.value = 'poll'
        schedule(250)
      }
    }
    function schedule(ms) {
      clearTimeout(timer)
      if (!stopped) timer = setTimeout(refresh, ms)
    }
    async function refresh() {
      if (stopped || inFlight) return
      inFlight = true
      const before = lastSeq
      try {
        const data = await request('/api/state' + query)
        if (stopped) return
        if (!stream && before === lastSeq && data.seq < lastSeq) lastSeq = -1
        accept(data, link.value === 'sse' ? 'sse' : 'poll')
        subscribe()
      } catch {
        if (stopped || before !== lastSeq) return
        stream?.close()
        stream = null
        lastSeq = -1
        link.value = 'local'
        // A dropped device/replay feed must never turn into a writable car
        // or a simulated film approval. Wait for a real simulator snapshot.
        state.value = { ...state.value, online: false, source: guardedSource ?? 'local' }
      } finally {
        inFlight = false
        schedule(link.value === 'sse' ? 15000 : 3000)
      }
    }
    post = async (field, value) => {
      if (stopped || pending.value || !validField(field, value) || link.value === 'connecting') return
      if (field === 'leftDoor' || field === 'rightDoor') {
        if (car.value.kind === 'observer' || (value && state.value.speed > 0)) return
      }
      if (field === 'speed' && value > 0 &&
          (!state.value.engine || state.value.leftDoor || state.value.rightDoor)) return
      if (link.value === 'local') {
        if (state.value.source !== 'local') return
        state.value = { ...state.value, [field]: value, seq: state.value.seq + 1,
          ...(field === 'engine' && !value ? { speed: 0 } : {}) }
        return
      }
      if (!state.value.online || state.value.source !== 'sim') return
      pending.value = field
      try {
        const updated = await request('/api/command', { method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ vehicleId: id, field, value }) })
        accept(updated, link.value === 'sse' ? 'sse' : 'poll')
      } catch (e) {
        if (!stopped) {
          notify('指令未确认 · ' + (e.name === 'TimeoutError' ? '请求超时' : e.message))
          refresh()
        }
      } finally {
        if (!stopped) pending.value = ''
      }
    }
    refresh()
  }, { immediate: true, flush: 'sync' })
  return { selected, car, state, link, pending, notice, notify,
    command: (field, value) => post(field, value) }
}
