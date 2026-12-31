"""Offline V07 regression probe. Never calls Cloud, run(), USB or serial drivers."""
import argparse
from concurrent.futures import Future
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True


def timeline(script, slow_read=False, stall=False, service_ms=0):
    spec = importlib.util.spec_from_file_location("patrol_replay", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    now = 10000
    module.time = SimpleNamespace(monotonic=lambda: now / 1000)
    module.log = lambda *_: None
    frames = []
    pending = []
    next_free = 0

    def send(name, args):
        nonlocal next_free
        cmd = dict(service_id=module.SERVICE, command_name=name, paras=args)
        frames.append((now - 10000, json.dumps(cmd, separators=(",", ":"))))
        next_free = max(now, next_free) + service_ms
        return True, "success"

    class Pool:
        def __init__(self, **kwargs):
            pass

        def submit(self, f, *args):
            future = Future()
            result = f(*args)  # deliver immediately, optionally delay the reply only
            if stall or service_ms:
                # Approximate synchronous reply at acceptance. Timeouts release
                # a client slot even when the command already reached the UART.
                delay = 2200 if stall else next_free - service_ms - now
                pending.append((now + min(delay, 2200), future, delay >= 2200))
            else:
                future.set_result(result)
            return future

    module.ThreadPoolExecutor = Pool
    sync = module.Synchronizer(SimpleNamespace(command=send))
    snapshot = dict(source="DEMO", workflow="roads-v4", status="RUNNING",
                    cars=[dict(id="V07", phase="巡检中")])
    for n in range(1500 if service_ms else 55):
        if slow_read and n == 13:
            now += 1100  # successful snapshot, still within the 1.2 s socket timeout
        for due, future, expired in pending:
            if now >= due and not future.done():
                future.set_result((False, "TimeoutError") if expired else (True, "success"))
        sync.step(snapshot)
        now += round(sync.poll * 1000)
    return frames


def prepare(project, out):
    def read(path):
        return (project / path).read_text(encoding="latin1")

    def part(src, start, end):
        i = src.index(start)
        return src[i:src.index(end, i)]

    source = read("USER/main.c")
    patrol = read("USER/patrol.c")
    wifi = read("HARDWARE/wifi/wifi.c")
    mqtt = read("HARDWARE/mqtt/mqtt.c")
    uart = read("HARDWARE/uart3/usart3.c")
    uart_h = read("HARDWARE/uart3/usart3.h")
    (out / "ring.inc").write_bytes("\n".join([
        part(uart_h, "#define USART3_RING_SIZE", "\n"),
        part(uart, "static volatile u8 USART3_Rx_Ring", "void usart3_Init"),
        part(uart, "void USART3_IRQHandler", "void usart3_ClearRxBuf"),
        part(uart, "uint8_t usart3_HasOverflow", "void Usart3_SendBuf"),
    ]).encode("latin1"))
    # Use actual handler, lease, reporting, and MQTT logic. No hardware setup
    # or private build headers. Only the PatrolVehicle path of Parse_HuaweiCmd.
    chunks = [
        read("USER/patrol.h"),
        part(patrol, "#define TOKEN_SIZE", "void Patrol_InitMotionTimer(void)"),
        patrol[patrol.index("void TIM5_IRQHandler(void)"):],
        wifi[wifi.index("void WIFI_SendData("):],
        mqtt[mqtt.index("#define MQTT_CLIENT_ID"):],
        part(source, "#define\t\tJSON_Tree_Format", "#define  RESPONSE_CMD"),
        part(source, "void MQTT_report()", " int main(void)"),
        part(source, "void Parse_HuaweiCmd(char *topic, char *payload)\n{",
             'if (strstr(payload, "Fen")') + "\n}",
    ]
    (out / "logic.inc").write_bytes("\n".join(chunks).encode("latin1"))
    exe = out / "probe.exe"
    subprocess.run(["gcc", "-std=c99", "-O1", "-I", str(out), str(HERE / "probe.c"),
                    "-o", str(exe)], check=True)
    return exe


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--helios", type=Path, default=HERE.parents[2] / "HELIOS")
    root = parser.parse_args().helios
    project = root / "01_小车Keil烧录/07巡检车_Keil工程/project"
    script = root / "03_数字大屏/全站协同/巡逻云同步/patrol_cloud_sync.py"
    with tempfile.TemporaryDirectory() as tmp:
        exe = prepare(project, Path(tmp))
        for case, expected, service in (("baseline", 0, 0), ("slow_read", 1, 0),
                                        ("stall", 0, 0), ("queue_fast", 0, 100),
                                        ("queue_loaded", 1, 320)):
            frames = timeline(script, slow_read=case == "slow_read", stall=case == "stall",
                              service_ms=service)
            times = [t for t, data in frames if "MoveCtrl" in data]
            gap = max(b - a for a, b in zip(times, times[1:]))
            print(f"{case}: moves={len(times)} max_gap_ms={gap}", flush=True)
            replay = "".join(f"{t} {data}\n" for t, data in frames)
            run = subprocess.run([str(exe), str(service)], input=replay, text=True,
                                 stdout=subprocess.PIPE, check=True)
            print(run.stdout, end="")
            assert f"stops={expected} " in run.stdout
            if service:
                assert f"overflow={expected} " in run.stdout


if __name__ == "__main__":
    main()
