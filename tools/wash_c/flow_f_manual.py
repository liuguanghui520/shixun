"""Open a verified Flow F release once. Edge owns the simulator lifetime."""
from __future__ import annotations

import ctypes
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading


ROOT = Path(__file__).absolute().parents[2]
VERSION = '7b8c009b30eb2be8'
MANIFEST = '6cb021799cf8d40572f47b55bd952efdb9d6375f516e3e100dd78efc89e077a9'
CACHE = ROOT / '.cache/flowF/manual'
DOWNLOADS = ROOT / 'output/FlowF/Downloads'
TITLE = '光热电站 · 全流程展示'
LANDING = '/pv/index.html?renderer=webgpu&scene=station&tour=0&view=normal&quality=cinema&light=gold&vehicleId=CAR_002'


def start_page(index: bytes, version: str) -> bytes:
    """One in-memory entry with the original module tags, styles and access policy."""
    if not re.fullmatch('[0-9a-f]{16}', version) or index.count(b'</body>') != 1:
        raise ValueError('无效的全流程展示入口。')
    # The production Vite modules are deferred. Set the requested URL before
    # their first evaluation. A reload goes to the normal, unmodified app.
    boot = r'''<style>
#flow-warm {position:fixed;inset:0;z-index:10000;display:grid;place-content:center;
  text-align:center;justify-items:center;color:#f0faf8;background:radial-gradient(ellipse at 50% 32%,#174951,#0a282d 70%)}
#flow-warm strong{font:600 clamp(23px,4vw,36px)/1.5 system-ui;margin:18px 0 8px}
#flow-warm small{font:15px/1.7 system-ui;color:#bdd8d6}
#flow-warm p{font:500 16px/1.6 system-ui;color:#95ead7;margin:24px 0 12px}
#flow-manual{font:14px/1.6 system-ui;color:#edf6f5;background:transparent;border:1px solid #ffffff52;
  border-radius:20px;padding:7px 18px;margin-top:14px;cursor:pointer}
#flow-manual:is(:focus-visible,:hover){background:#25595d}
</style>
<div id="flow-warm" data-phase="loading">
  <img src="/pv/mark.svg" alt="" width="54" height="54">
  <strong>塔式熔盐光热电站</strong>
  <small>无人巡检　·　六轴检修　·　双道清洗</small>
  <p role="status">正在加载电站与模拟车辆</p>
  <button type="button" id="flow-manual">转为手动操作</button>
</div><script>
(() => {
  const title = '光热电站 · 全流程展示'
  history.replaceState(null, '', '__LANDING__')
  document.title = title
  try {
    const key = 'car.cinema.quality.v1'
    localStorage.setItem(key, JSON.stringify({tier:3, aa:true, scale:null}))
  } catch {} // The cinema URL also selects auto scale in a fresh origin.

  const abort = new AbortController()
  const {signal} = abort
  const byId = id => document.getElementById(id)
  const cover = byId('flow-warm')
  const observer = new MutationObserver(schedule)
  let first = -1, pv, rendered = false, bed = false, timer, raf
  const phase = () => cover.dataset.phase
  function finish() {
    observer.disconnect()
    abort.abort()
    clearTimeout(timer)
    cancelAnimationFrame(raf)
    cover.remove()
  }
  function manual() {
    finish()
    if (phase()==='repair') byId('repair-exit')?.click()
  }
  function press(id, next, message) {
    const button = byId(id)
    if (!button || button.disabled || button.closest('[inert]') || !button.getClientRects().length) return
    cover.dataset.phase = next
    cover.querySelector('p').textContent = message
    button.click()
    schedule()
  }
  function schedule() {
    if (!raf && !signal.aborted) raf = requestAnimationFrame(advance)
  }
  function advance() {
    raf = 0
    const stage = document.querySelector('.stage')
    if (!stage || signal.aborted) return
    const d = stage.dataset
    if (d.status === 'error' || (d.buildId && d.buildId !== '__BUILD__')) return manual()
    if (d.status !== 'unity' || d.api !== 'WebGPU' || d.buildId !== '__BUILD__') return
    const patrol = d.vehicleId === 'CAR_003' && d.driveVehicle === 'CAR_003'
    if (phase() === 'flow') {
      if (stage.querySelector('#flow-show')) {
        cover.remove()
        clearTimeout(timer)
      }
      if (d.flowStep === 'patrol' && patrol && d.flowPaused === 'false' &&
          d.flow === 'true' && stage.querySelector('#flow-show:not([data-curtain])')) {
        document.title = title + ' · 巡检已启动'
        finish()
      } else if (d.flow !== 'true' || ['error','exit','done'].includes(d.flowStep)) finish()
      return
    }
    if (d.flow === 'true') return finish()
    const canvas = stage.querySelector('.viewport canvas[data-renderer="webgpu"]')
    if (!canvas || !canvas.clientWidth || !canvas.clientHeight || !canvas.width || !canvas.height) return
    if (document.hidden) return manual()
    const normal = d.stationView === 'normal'
    switch (phase()) {
      case 'loading':
        if (normal && rendered && pv === 'CAR_002' && d.vehicleId === pv && byId('drive-open')?.disabled === false) {
          press('station-repair','repair','正在准备六轴检修镜头')
          if (phase() === 'repair') timer = setTimeout(manual, 30000)
        }
        return
      case 'repair':
        if (d.stationView !== 'repair') return manual()
        if (d.repairPhase === 'showing' && d.repairPlaying === 'true') {
          if (d.repairPrepResult !== 'prepared' || !bed) return manual()
          press('repair-exit','return','正在返回基地')
        }
        return
      case 'return':
        if (normal && d.vehicleId === 'CAR_002') press('vehicle-CAR_003','switch','正在接入无人巡检车')
        return
      case 'switch':
        if (normal && pv === 'CAR_003' && d.vehicleId === pv) press('drive-open','drive','正在确认巡检路线')
        return
    }
    const frame = Number(d.driveFrame)
    if (!patrol || d.driveReady !== 'true' || d.driveMode !== 'manual' ||
        !Number.isSafeInteger(frame) || frame < 1 || document.hidden) return
    if (first === -1) first = frame
    if (frame <= first) return
    press('station-flow','flow','开始全流程展示')
  }

  // Only observe original, canvas-scoped receipts. Use the existing controls
  // on the next animation frame, never from inside engine callbacks.
  function receipt({type,detail:v}) {
    const canvas = document.querySelector('.viewport canvas')
    if (!canvas || v?.canvasId !== canvas.id || phase() === 'flow') return
    if (type === 'car-pv') pv = v.speed === 0 ? v.vehicleId : null
    if (type === 'car-cinema-render') rendered = v.tier===3 && v.resolve && v.passes>0
    if (type === 'car-repair' && phase() === 'repair') {
      if (v.engaged || v.reset || (v.playing && v.time > 2)) return scheduleManual()
      if (!v.playing && v.stage===1 && Math.abs(v.time-6.65)<.001) bed = true
    }
    schedule()
  }
  function scheduleManual() { queueMicrotask(() => { if (!signal.aborted) manual() }) }
  for (const type of ['car-pv','car-cinema-render','car-repair']) addEventListener(type, receipt, {signal})
  byId('flow-manual').addEventListener('click', manual, {signal})
  addEventListener('keydown', e => {
    if (cover.isConnected && e.key === 'Escape') {
      e.stopImmediatePropagation()
      manual()
    }
  }, {capture:true,signal})
  addEventListener('pagehide', finish, {once:true,signal})
  observer.observe(document.getElementById('app'), {subtree:true, childList:true, attributes:true,
    attributeFilter:['data-status','data-drive-frame','data-drive-ready','data-flow',
      'data-flow-step','data-flow-paused','data-curtain','data-repair-phase','data-repair-playing',
      'data-station-view','data-vehicle-id','disabled']})
})()
</script>'''
    script = boot.replace('__BUILD__', version).replace('__LANDING__', LANDING)
    return index.replace(b'</body>', script.encode('utf8') + b'</body>')


def launch(run, owner):
    # Read the requested snapshot before creating any private profile or port.
    meta, web, engine = run.rel.read(version=VERSION)
    run.rel.require(run.rel.sha(web['/pv/manifest.json']) == MANIFEST,
                    '全流程展示清单与批准快照不符。')
    run.check_drive_release(meta, web, engine)
    scripts = b'\n'.join(data for key, data in web.items() if key.endswith('.js'))
    run.rel.require(all(key in scripts for key in (b'station-flow', b'flow-show', b'flow_pause')),
                    '当前快照缺少全流程入口。')
    web['/start.html'] = start_page(web['/pv/index.html'], VERSION)
    run.rel.require(json.loads(run.preview.ADAPTER) == dict(mode='sim', replay=None, ingestAuth='disabled'),
                    '只允许本机独立模拟。')
    fleet = run.preview._fleet()
    for tag in ('CAR_001', 'CAR_002', 'CAR_003'):
        car = fleet.cars[tag]
        run.rel.require(car['source'] == 'sim' and car['online'] and car['engine']
                        and not (car['speed'] or car['leftDoor'] or car['rightDoor']),
                        '模拟车辆尚未就绪。')
    edge = run.find_edge()
    profile = owner.prepare(run, CACHE, DOWNLOADS)
    with run._DriveServer(web, engine, fleet, None) as server:
        server.RequestHandlerClass = run.Handler
        run.landing_url(server.origin)  # Reject any reserved or non-loopback address.
        args = [str(edge), f'--user-data-dir={profile}', '--profile-directory=Default',
                f'--disk-cache-dir={profile / "cache"}', f'--disk-cache-size={run.EDGE_DISK_CACHE_BYTES}',
                f'--crash-dumps-dir={CACHE / "crash"}', f'--log-file={os.environ["CHROME_LOG_FILE"]}',
                '--no-first-run', '--no-default-browser-check', '--disable-sync',
                '--disable-background-mode', '--disable-background-networking',
                '--window-size=1024,680', *run.GPU_FLAGS, '--app=' + server.origin + '/start.html']
        worker = threading.Thread(target=server.serve_forever, name='flow-f-loopback')
        worker.start()
        try:
            child = subprocess.Popen(args, cwd=ROOT, stdin=subprocess.DEVNULL,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            status = child.wait()
            if status:
                raise RuntimeError(f'独立 Edge 进程已退出，退出码 {status}。')
        finally:
            server.shutdown()
            server.disconnect()
            worker.join()


def main():
    if sys.version_info < (3, 11):
        raise RuntimeError('需要 Python 3.11 或更高版本。请参阅 Handoff/Start.md。')
    if (len(sys.argv) != 1 or ROOT.drive.upper() != 'D:' or ROOT == Path(ROOT.anchor)
            or Path(__file__).resolve().parent != ROOT / 'tools/wash_c'):
        raise ValueError('请在 D 盘项目根目录双击 Start-FlowF-RTX.cmd。')
    sys.path.insert(0, str(ROOT / 'tools/wash_c'))
    import drive_e_manual as owner
    owner.exclusive()  # The manual E and F launchers share a one-window budget.
    import run
    launch(run, owner)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        ctypes.windll.user32.MessageBoxW(None, str(exc), TITLE, 0x30)
        sys.exit(1)
