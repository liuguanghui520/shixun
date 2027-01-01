"""Stage a content-addressed WebGPU build and verify each file before switching manifests."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "build/staging/webgpu"
OUT = ROOT / "build/webgpu"
PARTS = {"loaderUrl": "loader.js", "dataUrl": "data", "frameworkUrl": "framework.js", "codeUrl": "wasm"}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(name, data):
    target = OUT / name
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf8")
    os.replace(temp, target)


def stage():
    paths = ["Build/webgpu." + suffix for suffix in PARTS.values()]
    for asset in sorted((SOURCE / "StreamingAssets").rglob("*")):
        if asset.is_file():
            paths.append(asset.relative_to(SOURCE).as_posix())
    files = {}
    for relative in paths:
        src = SOURCE / relative
        if not src.is_file() or SOURCE not in src.resolve().parents or not src.stat().st_size:
            raise ValueError(relative)
        files[relative] = sha(src)
    if (SOURCE / paths[3]).read_bytes()[:4] != b"\0asm":
        raise ValueError("Expected uncompressed WASM")
    version = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()[:16]
    prefix = f"/unity-webgpu/{version}/"
    for relative, digest in files.items():
        dest = OUT / version / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            shutil.copyfile(SOURCE / relative, dest)
        if sha(dest) != digest:
            raise ValueError(f"Checksum mismatch: {relative}")
    manifest = {"buildId": version, "api": "WebGPU", "sha256": files,
                "streamingAssetsUrl": prefix + "StreamingAssets"}
    manifest.update({key: prefix + "Build/webgpu." + ext for key, ext in PARTS.items()})
    write("candidate.json", manifest)
    print("Candidate", version)


def activate(version):
    candidate = json.loads((OUT / "candidate.json").read_text("utf8"))
    if version != candidate["buildId"] or len(version) != 16 or not all(x in "0123456789abcdef" for x in version):
        raise ValueError("Candidate changed")
    for relative, digest in candidate["sha256"].items():
        if sha(OUT / version / relative) != digest:
            raise ValueError(relative)
    write("manifest.json", candidate)
    print("Activated WebGPU", version)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--activate", metavar="VERIFIED_BUILD_ID")
    args = parser.parse_args()
    activate(args.activate) if args.activate else stage()
