"""Shared functions that read run result folders and the SoT. Used by the attack scenarios (scenarios/run.py) and the experiments (experiments/).

If an input is missing, writes a one-line reason to stderr and exits with code 2 (die).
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
# Files compared with the SoT at run time: policy (flows) and addresses (nodes). topology.yaml is not checked because its fingerprint changes even when only description strings change
SOT_KEYS = ("policy.yaml", "ipam.yaml")
_flows: ModuleType | None = None


def die(msg: str) -> NoReturn:
    """Writes a human-readable one-line reason to stderr and exits with code 2."""
    print(msg, file=sys.stderr)
    raise SystemExit(2)


def resolve_run_dir(arg: str | None, latest: Path = RESULTS / "LATEST") -> Path:
    """The folder in arg if given, otherwise the last run folder that the LATEST file points to."""
    if arg:
        run = Path(arg)
    else:
        if not latest.is_file():
            die(f"No run folder: no {latest} file (give one with --run-dir)")
        text = latest.read_text(encoding="utf-8").strip()
        if not text:                         # if an empty LATEST resolves to "." (current folder), it would read and write in the wrong place
            die(f"No run folder: the {latest} file is empty (give one with --run-dir)")
        run = Path(text)
    if not run.is_dir():
        die(f"No run folder: {run}")
    return run


def sot_match(run_dir: Path, target: str = "ot_target") -> bool | None:
    """Whether the run is based on the same SoT (policy, addresses) as now. Compares the input hashes in manifest.json with the current files.

    None (unknown) if there is no manifest, False if the hashes are missing or differ."""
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
    """topology, policy and explain of sot/<target> and flow id → flow dict. Empty dict for structures without explain.yaml."""
    d = REPO / "sot" / target
    if not d.is_dir():
        die(f"No SoT: {d}")

    def read(name: str) -> dict:
        path = d / name
        return yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}

    policy = read("policy.yaml")
    return {"topology": read("topology.yaml"), "policy": policy, "explain": read("explain.yaml"),
            "flows": {f["id"]: f for f in policy.get("flows", [])}}


def bindings_ip(path: Path = BINDINGS) -> dict[str, str]:
    """Real terminal (container) name → address. Read from the generated bindings.json."""
    if not path.is_file():
        die(f"No generated files: {path} (run ./live_ot/scripts/run.sh gen first)")
    return {e["node"]: e["ip"] for e in json.loads(path.read_text(encoding="utf-8"))["endpoints"]}


def flows_tool() -> ModuleType:
    """Flow verdict tools (live_ot/tools/flows.py): flow_cmd, run_in_node, read_drops, same_flow, in_drops. Loaded once."""
    global _flows
    if _flows is None:
        spec = importlib.util.spec_from_file_location("dt_flows", FLOWS_PY)
        _flows = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_flows)
    return _flows
