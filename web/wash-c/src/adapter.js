// A 200 header may arrive before the cold WebGPU frame has yielded long
// enough to read its body. The caller's abort always outranks our deadline.
export async function confirmSimulator(signal, strict = false) {
  if (typeof window.fetch !== 'function') return false
  for (const ms of [8000, 6000]) {
    if (signal.aborted) return false
    const deadline = AbortSignal.timeout(ms)
    try {
      const response = await window.fetch('/api/adapter', {
        cache:'no-store', mode:'same-origin', redirect:'error',
        signal:AbortSignal.any([signal, deadline])
      })
      if (signal.aborted || !response.ok) return false
      const info = await response.json()
      // Never retry, or promote, an explicit rejection or a conflicting source.
      if (signal.aborted || info?.mode !== 'sim' || info.replay != null ||
          (strict && (info.replay !== null || info.ingestAuth !== 'disabled')) ||
          (Object.hasOwn(info, 'ingestAuth') && info.ingestAuth !== 'disabled')) return false
      if (!deadline.aborted) return true
    } catch (error) {
      // Fetch and body stream interruptions may surface as a network TypeError.
      if (signal.aborted || !(deadline.aborted || error?.name === 'TimeoutError' ||
          error?.name === 'AbortError' || error instanceof TypeError)) return false
    }
  }
  return false
}
