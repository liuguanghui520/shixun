"""Import this workspace's project IAM settings once over an authorized USB cable."""
from pathlib import Path
import argparse
import json
import subprocess

PACKAGE = "com.chongqing.cspstation.cloud"
MAIN = PACKAGE + "/com.chongqing.cspstation.MainActivity"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--adb", default="adb")
    parser.add_argument("--port", default="5037")
    parser.add_argument("--serial", required=True)
    args = parser.parse_args()
    base = [args.adb, "-P", args.port, "-s", args.serial]
    def run(*cmd, **options):
        return subprocess.run(base + list(cmd), timeout=15, check=options.pop("check", True), **options)

    if run("get-state", capture_output=True).stdout.strip() != b"device":
        raise SystemExit("Connect the selected tablet and authorize USB debugging.")
    if run("shell", "pidof", PACKAGE, capture_output=True, check=False).stdout.strip():
        raise SystemExit("Close the app before import.")
    path = Path(__file__).resolve().parents[1] / "backend" / "vehicle-ids.json"
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    cfg = {k: raw[k] for k in ("host", "PROJECT", "INSTANCE", "V02", "V07", "V10")}
    cfg["iam"] = {k: raw["iam"][k] for k in ("domain", "user", "password", "region")}
    app = ["shell", "-T", "run-as", PACKAGE]
    run(*app, "mkdir", "-p", "no_backup")
    run(*app, "tee", "no_backup/iotda.import", input=json.dumps(cfg).encode(), stdout=subprocess.DEVNULL)
    try:
        run("shell", "am", "start", "-W", "-n", MAIN)
        import time
        for _ in range(25):
            if (run(*app, "test", "-s", "no_backup/iotda.bin", check=False).returncode == 0
                    and run(*app, "test", "-e", "no_backup/iotda.import", check=False).returncode != 0):
                print("Encrypted profile present, import file removed.")
                return
            time.sleep(.25)
        raise SystemExit("Import not confirmed.")
    finally:
        run(*app, "rm", "-f", "no_backup/iotda.import")


if __name__ == "__main__":
    main()
