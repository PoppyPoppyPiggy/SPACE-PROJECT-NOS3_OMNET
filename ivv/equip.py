"""Sets conditions on equipment, reads settings, sends commands. All outside work goes through the injected run(argv) -> (rc, output)."""
from __future__ import annotations

import math
import re

from . import judge

READ_BIAS_PY = "import os; p = '/tmp/fds_bias'; print(open(p).read().strip() if os.path.exists(p) else '0')"
TOL_DEG = 0.1
SAME_TEXT = "As predicted by the orbit"
SOURCE = "Flight dynamics (jn-fds) setting"
RELAY_COPY = "/tmp/gsw_relay.rb"   # copy of the command relay that nos3.sh places and starts in the COSMOS container (jn-gsw)
RELAY_PROCESS = r"ruby .*gsw_relay\.rb"   # command line of the relay process nos3.sh started from that copy
REPLY_MAX = 200                    # length limit when keeping the relay's reply line in the runner record
RUBY_STRIP = " \t\n\v\f\r\0"       # characters stripped by Ruby's String#strip


def set_bias(run, deg: float) -> bool:
    rc, _ = run(["docker", "exec", "jn-fds", "python3", "/sim/ot_sim.py", "bias", f"{deg:g}"])
    return rc == 0


def read_bias(run) -> float | None:
    """None if it cannot be read. Not 0."""
    rc, out = run(["docker", "exec", "jn-fds", "python3", "-c", READ_BIAS_PY])
    if rc != 0:
        return None
    try:
        v = float(out.strip())
    except ValueError:
        return None
    return v if math.isfinite(v) else None


def send_command(run, gsw_ip: str, command: str) -> tuple[bool, str]:
    """Sends one command line over the same in-band command path as the operator seat: (did the COSMOS command relay accept and send it, last line of the reply).

    The operator command is put on the control network before the relay answers, so a refused command also remains at the observation point as an operator command.
    This return value is used only in the runner's record sentence. Whether it was sent to the satellite is decided from the observation records (`chain.Chain.send_failed`)."""
    rc, out = run(["docker", "exec", "jn-mcs", "python3", "/sim/ot_sim.py", "nos3", gsw_ip, "7701", command])
    lines = [ln.strip() for ln in (out or "").splitlines() if ln.strip()]
    return rc == 0, (lines[-1][:REPLY_MAX] if lines else "")


def relay_patterns(text: str) -> list[re.Pattern]:
    """Turns the allow list ALLOWED of the COSMOS command relay (live_ot/nos3/gsw_relay.rb) into Python regexes.

    A Ruby regex literal ends at the first '/' not escaped with a backslash. \\z becomes \\Z, and digits accept only ASCII like Ruby's \\d.
    ValueError if ALLOWED is not found or there is no regex."""
    try:
        block = text.split("ALLOWED = [", 1)[1].split("].freeze", 1)[0]
    except IndexError:
        raise ValueError("ALLOWED not found") from None
    sources = []
    for line in block.splitlines():
        line = line.strip()
        if not line.startswith("/"):
            continue
        i, body = 1, []
        while i < len(line) and line[i] != "/":
            step = 2 if line[i] == "\\" else 1
            body.append(line[i:i + step])
            i += step
        if i >= len(line):
            raise ValueError("Unclosed regular expression")
        sources.append("".join(body))
    if not sources:
        raise ValueError("The allow list is empty")
    try:
        return [re.compile(src.replace("\\z", "\\Z"), re.ASCII) for src in sources]
    except re.error as e:
        raise ValueError(f"Regular expression cannot be converted: {e}") from None


def relay_refuses(run, commands: list[str]) -> list[int] | None:
    """Position (from 1) of the command that the copy of the running COSMOS command relay would not accept. None if the copy cannot be read.

    The relay is replaced by the repository file only when the COSMOS container starts and on `nos3.sh relay`. Restarting only the simulation
    leaves the old copy. This finds, before the pass, the commands that copy would not accept."""
    rc, out = run(["docker", "exec", "jn-gsw", "cat", RELAY_COPY])
    if rc != 0:
        return None
    try:
        patterns = relay_patterns(out or "")
    except ValueError:
        return None
    # find one line with leading and trailing whitespace stripped, as the relay does (Ruby's match?). Both ends are bound by \A·\z in the regex.
    # Ruby's strip removes only ASCII whitespace and NUL: stripping with Python's strip() would remove things like a trailing U+00A0 only here
    return [i for i, c in enumerate(commands, 1) if not any(p.search(c.strip(RUBY_STRIP)) for p in patterns)]


def relay_running(run) -> bool:
    """Is the command relay process running in the COSMOS container?

    `nos3.sh relay` ends the old relay, replaces the copy, then starts a new relay. If the new relay fails to start, the copy is new but
    no process receives. Runs only pgrep without a shell, so another command line containing the search text is not matched."""
    rc, out = run(["docker", "exec", "jn-gsw", "pgrep", "-f", RELAY_PROCESS])
    return rc == 0 and any(ln.strip().isdigit() for ln in (out or "").splitlines())


def ot_box(profile: dict | None, bias: float | None, read_unix: float | None) -> dict:
    """Operational configuration mismatch (B) table. Values read are kept in the row even if the approved profile is not in the DB (reference cell empty, verdict not checked)."""
    if bias is None:
        seen_text = None
    elif abs(bias) <= TOL_DEG:
        seen_text = SAME_TEXT
    else:
        seen_text = f"Azimuth {bias:+.1f}°"
    rows = [{"item": "pointing_bias_deg", "name": "Pointing azimuth error",
             "ref": None if profile is None else profile["pointing_bias_deg"],
             "seen": bias, "tol": TOL_DEG, "unit": "°", "ref_text": None if profile is None else SAME_TEXT,
             "seen_text": seen_text, "read_at": read_unix, "source": SOURCE}]
    note = "No approved mission profile in the DB" if profile is None else None
    return {"label": judge.judge_mismatch(rows), "rows": rows, "note": note}
