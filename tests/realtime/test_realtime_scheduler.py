"""Real-time scheduler test: are TAP frames read while the simulation lags behind the wall clock?

The INET 4.5.4 RealTimeScheduler reads external devices only when there is time to wait. When the simulation lags
(Qtenv normal Run mode, load overload) it reads no external frames at all. dtwin::DtRealTimeScheduler
reads every 1 ms while lagging. The two schedulers are compared on the overload network in model/test/realtime.
Uses a user and network namespace (unshare), so no sudo is needed.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from toolchain import have_dtwin_build

PROBE = Path(__file__).with_name("probe.py")
UNSHARE = ["unshare", "--user", "--map-root-user", "--net"]   # user and network namespace (creates the TAP without sudo)


def can_unshare() -> bool:
    if shutil.which("unshare") is None:
        return False
    return subprocess.run(UNSHARE + ["true"], capture_output=True).returncode == 0


pytestmark = pytest.mark.skipif(not (have_dtwin_build() and can_unshare()),
                                reason="one of libdtwin.so, the INET emulation build or user namespaces is missing")


def probe(config: str, tmp_path: Path) -> dict:
    p = subprocess.run(UNSHARE + [sys.executable, str(PROBE), config, str(tmp_path / config)],
                       capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, p.stdout[-1500:] + p.stderr[-1500:]
    return json.loads(p.stdout.strip().splitlines()[-1])


def test_dt_scheduler_reads_tap_while_behind(tmp_path):
    r = probe("Dt", tmp_path)
    assert r["read"] >= 0.95 * r["sent"], r
    assert r["dt_line"].startswith("DtRealTimeScheduler: tried reading external input"), r


def test_inet_scheduler_starves_tap_while_behind(tmp_path):
    """Records the weakness of the original. If INET fixes this behaviour, this test fails, which signals that the extension is no longer needed."""
    r = probe("Inet", tmp_path)
    assert r["read"] < 0.5 * r["sent"], r
