"""Setup tool tests: preview of the isolated INET build script, install check (doctor), install guide path in env.sh."""
import os
import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def run(argv, env=None):
    """Runs one command from the repository root. env is laid over the current environment."""
    return subprocess.run(argv, cwd=REPO, env={**os.environ, **(env or {})},
                          capture_output=True, text=True, timeout=120)


def test_build_script_dry_run_points_at_repo_patches(tmp_path):
    """The preview shows the repository's INET patch folder and patch list, and does not create the copy folder."""
    r = run(["bash", "tools/setup/build-inet-emu.sh", "--dry-run"], env={"LIVE_INET_EMU": str(tmp_path / "emu")})
    assert r.returncode == 0, r.stderr
    assert str(REPO / "tools" / "inet-patches") in r.stdout
    assert "0001-bpdu-cfg-serializer.patch" in r.stdout
    assert not (tmp_path / "emu").exists()


def test_doctor_reports_missing_omnet_and_keeps_going(tmp_path):
    """Without OMNeT++ it does not stop, checks the later items (Python) too, and ends with 1."""
    r = run(["bash", "tools/setup/doctor.sh"],
            env={"LIVE_OMNET_ROOT": str(tmp_path / "x"), "LIVE_INET_EMU": str(tmp_path / "y"),
                 "NOS3_DIR": str(tmp_path / "z")})
    assert r.returncode == 1
    assert re.search(r"^\[missing\] OMNeT\+\+", r.stdout, re.M)
    assert re.search(r"^\[(ok|missing)\] Python", r.stdout, re.M)
    assert re.search(r"^\d+ of \d+ required items ready$", r.stdout, re.M)


def test_doctor_accepts_fake_installs(tmp_path):
    """A folder with setenv, Version and libINET.so counts as installed (version number from the Version file)."""
    omnet, inet = tmp_path / "omnetpp", tmp_path / "inet"
    omnet.mkdir()
    (omnet / "setenv").write_text("")
    (omnet / "Version").write_text("omnetpp-6.0.3\n")
    (inet / "src").mkdir(parents=True)
    (inet / "setenv").write_text("")
    (inet / "src" / "libINET.so").write_text("")
    r = run(["bash", "tools/setup/doctor.sh"], env={"LIVE_OMNET_ROOT": str(omnet), "LIVE_INET_EMU": str(inet)})
    assert re.search(r"^\[ok\] OMNeT\+\+ — .*6\.0\.3", r.stdout, re.M)
    assert re.search(r"^\[ok\] INET emulation build", r.stdout, re.M)


def _env_hint(env):
    """Path of the script that env.sh, when sourced, stops with and points to when nothing is installed."""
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
