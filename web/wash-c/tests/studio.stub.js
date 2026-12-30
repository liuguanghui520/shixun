// Stub only the GPU-bound Three.js module. Vue lifecycle and bridge code remain real.
export function createStudio(canvas, state, metrics) {
  window.three.started++
  if (window.three.fail) throw new Error('No WebGL context')
  window.three.state = state
  metrics({ fps:44, api:'WebGL 2' })
  return {
    apply(next) { window.three.state = next },
    dispose() { window.three.disposed++ }
  }
}
