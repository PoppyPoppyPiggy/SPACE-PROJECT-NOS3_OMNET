"""External install locations used by the tests, and a helper that runs model/test test networks with Cmdenv.

Install locations can be changed with environment variables; the default is the home folder (same defaults as live_ot/scripts/env.sh).
"""
import os
import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OMNET = Path(os.environ.get("LIVE_OMNET_ROOT", Path.home() / "omnetpp-6.0.3"))
INET = Path(os.environ.get("LIVE_INET_EMU", Path.home() / "inet-4.5.4-emu"))   # INET build with the emulation feature on
NOS3 = Path(os.environ.get("NOS3_DIR", Path.home() / "nos3"))
KIT42 = Path(os.environ.get("NOS3_42_KIT", Path.home() / ".nos3" / "42" / "Kit"))   # 42 source (time and coordinate conversion)

DTWIN_LIB = REPO / "model" / "src" / "libdtwin.so"
INET_LIB = INET / "src" / "libINET.so"
NO_DTWIN_BUILD = "no libdtwin.so or INET emulation build"   # reason shown when skipping


def have_dtwin_build() -> bool:
    """Are both libdtwin.so and the INET emulation build present? If not, tests that run inside INET are skipped."""
    return DTWIN_LIB.exists() and INET_LIB.exists()


def cmdenv_command(test_dir: Path, *args: str, exec_opp_run: bool = False) -> str:
    """bash command line that runs omnetpp.ini in test_dir with Cmdenv. args are appended as is (add quotes if needed).

    With exec_opp_run, bash is replaced by opp_run so that signals (SIGTERM) go straight to the simulation.
    """
    exclusions = ";".join((INET / ".nedexclusions").read_text().split())
    opp_run = "exec opp_run" if exec_opp_run else "opp_run"
    return (f"source {OMNET}/setenv -q; source {INET}/setenv -q; "
            f"{opp_run} -u Cmdenv -l {INET}/src/INET -l {REPO}/model/src/dtwin "
            f"-n {REPO}/model/ned:{test_dir}:{INET}/src -x '{exclusions}' -f omnetpp.ini " + " ".join(args))


def run_cmdenv(test_dir: Path, *args: str, timeout: float) -> subprocess.CompletedProcess:
    """Runs cmdenv_command in test_dir. On failure it shows the end of the output and stops."""
    p = subprocess.run(["bash", "-c", cmdenv_command(test_dir, *args)], cwd=test_dir,
                       capture_output=True, text=True, timeout=timeout)
    assert p.returncode == 0, p.stdout[-2000:] + p.stderr[-2000:]
    return p


def read_sca_files(result_dir: Path) -> str:
    """All .sca files in the result folder joined together."""
    return "\n".join(f.read_text() for f in result_dir.glob("*.sca"))


def scalar_reader(sca_text: str, network: str):
    """Returns a function scalar(module, name) that finds a scalar value in sca content. module is a path under network; None if missing."""
    def scalar(module: str, name: str) -> float | None:
        m = re.search(rf"^scalar {re.escape(network)}\.{re.escape(module)} {re.escape(name)} (\S+)$", sca_text, re.M)
        return float(m.group(1)) if m else None
    return scalar
