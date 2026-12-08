#!/usr/bin/env python3
"""Run manifest: records which sources, generated files, builds and images this run used (design 01 §3.5)."""
import argparse
import hashlib
import json
import os
import platform
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent


def sha256_of(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def container_images(bindings_path: Path) -> dict:
    """"image ID PID" (docker inspect) for each real terminal container. For the record only, so a failure does not block the run, but it is recorded as it is."""
    containers = {}
    try:
        bindings = json.loads(bindings_path.read_text())
        for e in bindings["endpoints"]:
            out = subprocess.run(["docker", "inspect", "-f", "{{.Image}} {{.State.Pid}}", e["container"]],
                                 capture_output=True, text=True)
            containers[e["container"]] = out.stdout.strip() or f"(none: {out.stderr.strip()})"
    except Exception as exc:
        containers["error"] = str(exc)
    return containers


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", type=Path, required=True)
    ap.add_argument("--config", required=True)
    ap.add_argument("--ui", required=True)
    ap.add_argument("command", nargs="*")
    a = ap.parse_args()
    inet = Path(os.environ.get("LIVE_INET_EMU", str(Path.home() / "inet-4.5.4-emu")))
    files = sorted([*(REPO / "sot" / "ot_target").glob("*.yaml"), *(ROOT / "simulations").glob("*.ini"),
                    *(ROOT / "simulations" / "generated").glob("*"), *(REPO / "model" / "ned").rglob("*.ned")])
    features_file = inet / ".pilot-a-features"   # features enabled in the isolated INET build (tools/setup/build-inet-emu.sh)
    features = features_file.read_text().split("\n") if features_file.exists() else None
    manifest = {
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "config": a.config, "ui": a.ui, "command": a.command,
        "host": {"platform": platform.platform(), "python": platform.python_version()},
        "inet_emu": {"path": str(inet), "libINET_sha256": sha256_of(inet / "src" / "libINET.so"), "features": features},
        "image": os.environ.get("LIVE_IMAGE", ""),
        "containers": container_images(ROOT / "simulations" / "generated" / "bindings.json"),
        "inputs": {str(f.relative_to(REPO)): sha256_of(f) for f in files if f.is_file()},
    }
    (a.run_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
