"""실행 결과 공용 읽기(tools/runs.py) 시험: 실행 폴더 찾기, SoT 읽기, 생성물 주소표, 실행 당시 SoT와의 일치."""
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("dt_runs_test", REPO / "tools" / "runs.py")
runs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runs)


def test_resolve_run_dir_uses_latest(tmp_path):
    run = tmp_path / "20261116-133105-Run"
    run.mkdir()
    latest = tmp_path / "LATEST"
    latest.write_text(f"{run}\n")
    assert runs.resolve_run_dir(None, latest) == run


def test_resolve_run_dir_missing_exits_2(tmp_path):
    latest = tmp_path / "LATEST"
    latest.write_text(str(tmp_path / "gone"))
    with pytest.raises(SystemExit) as e:
        runs.resolve_run_dir(None, latest)
    assert e.value.code == 2


def test_resolve_run_dir_without_latest_exits_2(tmp_path):
    with pytest.raises(SystemExit) as e:
        runs.resolve_run_dir(None, tmp_path / "LATEST")
    assert e.value.code == 2


def test_resolve_run_dir_empty_latest_exits_2(tmp_path):
    """빈 LATEST가 "."(지금 폴더)로 풀려 엉뚱한 곳에 보고를 쓰지 않는다."""
    latest = tmp_path / "LATEST"
    latest.write_text("\n")
    with pytest.raises(SystemExit) as e:
        runs.resolve_run_dir(None, latest)
    assert e.value.code == 2


def _manifest(run, policy, ipam):
    (run / "manifest.json").write_text(json.dumps({"inputs": {"sot/ot_target/policy.yaml": policy,
                                                              "sot/ot_target/ipam.yaml": ipam}}))


def test_sot_match_compares_policy_and_ipam(tmp_path):
    now = {n: hashlib.sha256((REPO / "sot" / "ot_target" / n).read_bytes()).hexdigest()
           for n in ("policy.yaml", "ipam.yaml")}
    _manifest(tmp_path, now["policy.yaml"], now["ipam.yaml"])
    assert runs.sot_match(tmp_path) is True
    _manifest(tmp_path, "0" * 64, now["ipam.yaml"])           # 그 실행 뒤에 정책이 바뀌었다
    assert runs.sot_match(tmp_path) is False


def test_sot_match_without_manifest_is_none(tmp_path):
    assert runs.sot_match(tmp_path) is None


def test_load_sot_counts():
    """load_sot가 정책 파일의 흐름을 빠짐없이 읽는다. 수는 박지 않고 파일에서 센다(흐름을 더해도 이 시험은 그대로다)."""
    import yaml
    policy = yaml.safe_load((REPO / "sot" / "ot_target" / "policy.yaml").read_text(encoding="utf-8"))
    sot = runs.load_sot()
    assert sorted(sot["flows"]) == sorted(f["id"] for f in policy["flows"])
    assert sum(f["expect"] == "deny" for f in sot["flows"].values()) == sum(f["expect"] == "deny" for f in policy["flows"])
    assert "REC-0003" in sot["explain"]["sparta"]["techniques"]


def test_bindings_missing_exits_2(tmp_path):
    with pytest.raises(SystemExit) as e:
        runs.bindings_ip(tmp_path / "bindings.json")
    assert e.value.code == 2
