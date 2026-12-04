#!/usr/bin/env python3
"""실행 manifest: 어떤 원본·생성물·빌드·이미지로 이 실행을 했는지 기록한다(설계 01 §3.5)."""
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
SOT = REPO / "sot" / "current_02"
GEN = ROOT / "simulations" / "generated"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def input_files() -> list[Path]:
    """해시를 남길 입력: SoT, 실행 설정, 생성물, 프로젝트 NED."""
    return sorted([*SOT.glob("*.yaml"), *(ROOT / "simulations").glob("*.ini"),
                   *GEN.glob("*"), *(REPO / "model" / "ned").rglob("*.ned")])


def container_identities() -> dict[str, str]:
    """컨테이너마다 '이미지 ID, PID'. 기록용이므로 실패해도 실행은 막지 않되, 사실대로 남긴다."""
    containers = {}
    try:
        bindings = json.loads((GEN / "bindings.json").read_text())
        for e in bindings["endpoints"]:
            out = subprocess.run(["docker", "inspect", "-f", "{{.Image}} {{.State.Pid}}", e["container"]],
                                 capture_output=True, text=True)
            containers[e["container"]] = out.stdout.strip() or f"(없음: {out.stderr.strip()})"
    except Exception as exc:
        containers["error"] = str(exc)
    return containers


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", type=Path, required=True)
    ap.add_argument("--config", required=True)
    ap.add_argument("--ui", required=True)
    ap.add_argument("command", nargs="*")
    args = ap.parse_args()
    inet = Path(os.environ.get("LIVE_INET_EMU", str(Path.home() / "inet-4.5.4-emu")))
    files = input_files()
    image = os.environ.get("LIVE_IMAGE", "")
    containers = container_identities()
    features_file = inet / ".pilot-a-features"  # pilot_a/scripts/build-inet-emu.sh가 남긴 켜진 기능 목록
    features = features_file.read_text().split("\n") if features_file.exists() else None
    manifest = {
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "config": args.config, "ui": args.ui, "command": args.command,
        "host": {"platform": platform.platform(), "python": platform.python_version()},
        "inet_emu": {"path": str(inet), "libINET_sha256": sha(inet / "src" / "libINET.so"), "features": features},
        "image": image, "containers": containers,
        "inputs": {str(f.relative_to(REPO)): sha(f) for f in files if f.is_file()},
    }
    (args.run_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
