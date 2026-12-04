"""실행 결과 폴더와 SoT를 읽는 공용 함수. 공격 시나리오(scenarios/run.py)와 실험(experiments/)이 같이 쓴다.

입력이 없으면 한 줄 이유를 stderr에 쓰고 종료 코드 2로 끝낸다(die).
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import NoReturn

import yaml

REPO = Path(__file__).resolve().parents[1]
RESULTS = REPO / "live_ot" / "results"
BINDINGS = REPO / "live_ot" / "simulations" / "generated" / "bindings.json"
FLOWS_PY = REPO / "live_ot" / "tools" / "flows.py"
# 실행 당시 SoT와 비교할 파일: 정책(흐름)과 주소(노드). topology.yaml은 설명 문자열만 바뀌어도 지문이 달라져서 보지 않는다
SOT_KEYS = ("policy.yaml", "ipam.yaml")
_flows: ModuleType | None = None


def die(msg: str) -> NoReturn:
    """사람이 읽을 이유 한 줄을 stderr에 쓰고 종료 코드 2로 끝낸다."""
    print(msg, file=sys.stderr)
    raise SystemExit(2)


def resolve_run_dir(arg: str | None, latest: Path = RESULTS / "LATEST") -> Path:
    """arg가 있으면 그 폴더, 없으면 LATEST 파일이 가리키는 마지막 실행 폴더."""
    if arg:
        run = Path(arg)
    else:
        if not latest.is_file():
            die(f"실행 폴더 없음: {latest} 파일 없음(--run-dir로 지정)")
        text = latest.read_text(encoding="utf-8").strip()
        if not text:                         # 빈 LATEST가 "."(지금 폴더)로 풀리면 엉뚱한 곳을 읽고 쓴다
            die(f"실행 폴더 없음: {latest} 파일이 비어 있음(--run-dir로 지정)")
        run = Path(text)
    if not run.is_dir():
        die(f"실행 폴더 없음: {run}")
    return run


def sot_match(run_dir: Path, target: str = "ot_target") -> bool | None:
    """그 실행이 지금과 같은 SoT(정책·주소) 기준인가. manifest.json의 입력 해시값과 지금 파일을 비교한다.

    manifest가 없으면 None(알 수 없음), 해시값이 없거나 다르면 False."""
    manifest = run_dir / "manifest.json"
    if not manifest.is_file():
        return None
    inputs = json.loads(manifest.read_text(encoding="utf-8")).get("inputs", {})
    for name in SOT_KEYS:
        rel = f"sot/{target}/{name}"
        if inputs.get(rel) != hashlib.sha256((REPO / rel).read_bytes()).hexdigest():
            return False
    return True


def load_sot(target: str = "ot_target") -> dict:
    """sot/<target>의 topology·policy·explain과 흐름 id → 흐름 사전. explain.yaml이 없는 구조는 빈 사전."""
    d = REPO / "sot" / target
    if not d.is_dir():
        die(f"SoT 없음: {d}")

    def read(name: str) -> dict:
        path = d / name
        return yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}

    policy = read("policy.yaml")
    return {"topology": read("topology.yaml"), "policy": policy, "explain": read("explain.yaml"),
            "flows": {f["id"]: f for f in policy.get("flows", [])}}


def bindings_ip(path: Path = BINDINGS) -> dict[str, str]:
    """실제 단말(컨테이너) 이름 → 주소. 생성물 bindings.json에서 읽는다."""
    if not path.is_file():
        die(f"생성물 없음: {path} (./live_ot/scripts/run.sh gen을 먼저 실행)")
    return {e["node"]: e["ip"] for e in json.loads(path.read_text(encoding="utf-8"))["endpoints"]}


def flows_tool() -> ModuleType:
    """흐름 판정 도구(live_ot/tools/flows.py): flow_cmd, run_in_node, read_drops, same_flow, in_drops. 한 번만 읽는다."""
    global _flows
    if _flows is None:
        spec = importlib.util.spec_from_file_location("dt_flows", FLOWS_PY)
        _flows = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_flows)
    return _flows
