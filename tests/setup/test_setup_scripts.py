"""설치 도구 시험: 격리 INET 빌드 스크립트의 미리 보기, 설치 점검(doctor), env.sh의 설치 안내 경로."""
import os
import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def run(argv, env=None):
    """저장소 루트에서 명령 하나를 돌린다. env는 지금 환경 위에 덮어쓴다."""
    return subprocess.run(argv, cwd=REPO, env={**os.environ, **(env or {})},
                          capture_output=True, text=True, timeout=120)


def test_build_script_dry_run_points_at_repo_patches(tmp_path):
    """미리 보기는 저장소의 INET 패치 폴더와 패치 목록을 보이고, 사본 폴더를 만들지 않는다."""
    r = run(["bash", "tools/setup/build-inet-emu.sh", "--dry-run"], env={"LIVE_INET_EMU": str(tmp_path / "emu")})
    assert r.returncode == 0, r.stderr
    assert str(REPO / "tools" / "inet-patches") in r.stdout
    assert "0001-bpdu-cfg-serializer.patch" in r.stdout
    assert not (tmp_path / "emu").exists()


def test_doctor_reports_missing_omnet_and_keeps_going(tmp_path):
    """OMNeT++가 없어도 멈추지 않고 뒤 항목(Python)까지 본 뒤 1로 끝난다."""
    r = run(["bash", "tools/setup/doctor.sh"],
            env={"LIVE_OMNET_ROOT": str(tmp_path / "x"), "LIVE_INET_EMU": str(tmp_path / "y"),
                 "NOS3_DIR": str(tmp_path / "z")})
    assert r.returncode == 1
    assert re.search(r"^\[없음\] OMNeT\+\+", r.stdout, re.M)
    assert re.search(r"^\[(ok|없음)\] Python", r.stdout, re.M)
    assert re.search(r"^필수 \d+개 중 \d+개 준비됨$", r.stdout, re.M)


def test_doctor_accepts_fake_installs(tmp_path):
    """setenv·Version·libINET.so가 있는 폴더는 설치된 것으로 본다(판 번호는 Version 파일)."""
    omnet, inet = tmp_path / "omnetpp", tmp_path / "inet"
    omnet.mkdir()
    (omnet / "setenv").write_text("")
    (omnet / "Version").write_text("omnetpp-6.0.3\n")
    (inet / "src").mkdir(parents=True)
    (inet / "setenv").write_text("")
    (inet / "src" / "libINET.so").write_text("")
    r = run(["bash", "tools/setup/doctor.sh"], env={"LIVE_OMNET_ROOT": str(omnet), "LIVE_INET_EMU": str(inet)})
    assert re.search(r"^\[ok\] OMNeT\+\+ — .*6\.0\.3", r.stdout, re.M)
    assert re.search(r"^\[ok\] INET 에뮬레이션 빌드", r.stdout, re.M)


def _env_hint(env):
    """env.sh를 source했을 때 설치가 없다고 멈추며 안내하는 스크립트 경로."""
    r = run(["bash", "-c", "source live_ot/scripts/env.sh"], env=env)
    assert r.returncode != 0
    m = re.search(r"([\w./-]+\.sh)", r.stderr)
    assert m, r.stderr
    return m.group(1)


def test_env_hint_for_missing_omnet_names_existing_script(tmp_path):
    hint = _env_hint({"LIVE_OMNET_ROOT": str(tmp_path / "none"), "LIVE_INET_EMU": str(tmp_path / "none2")})
    assert (REPO / hint).is_file(), hint


def test_env_hint_for_missing_inet_build_names_existing_script(tmp_path):
    omnet, inet = tmp_path / "omnetpp", tmp_path / "inet"
    omnet.mkdir()
    (omnet / "setenv").write_text("")
    inet.mkdir()
    (inet / "setenv").write_text("")
    hint = _env_hint({"LIVE_OMNET_ROOT": str(omnet), "LIVE_INET_EMU": str(inet)})
    assert (REPO / hint).is_file(), hint
