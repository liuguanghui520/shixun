const key = 'car.cinema.autoplay.v1'

// An explicit replay URL can override the preference, never the scene or mode.
// Read storage lazily: even accessing window.localStorage can throw in private frames.
export function autoplay(search, storage) {
  const params = new URLSearchParams(search)
  if (params.get('scene') !== 'autumn' || params.get('tour') !== '1' ||
      params.has('still') || params.getAll('present').includes('1')) return false

  const overrides = params.getAll('intro')
  if (overrides.includes('0')) return false
  if (overrides.includes('1')) return true

  try {
    const saved = (storage === undefined ? globalThis.localStorage : storage)?.getItem(key)
    return saved !== '0' && saved !== 'false'
  } catch {
    return true
  }
}

// The caller owns the current UI state, including when persistence is unavailable.
export function saveAutoplay(storage, enabled) {
  if (typeof enabled !== 'boolean') return false
  try {
    const target = storage === undefined ? globalThis.localStorage : storage
    target.setItem(key, enabled ? '1' : '0')
    return true
  } catch {
    return false
  }
}
