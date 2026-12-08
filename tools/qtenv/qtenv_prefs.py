#!/usr/bin/env python3
"""Sets the Qtenv screen settings before the run (~/.qtenvrc, [InspectorPreferences]).

    qtenv_prefs.py LiveOt [--qtenvrc PATH] [--local RUN_DIR/.qtenvrc]

- Shows the "display name" (display-name in generated.ini = Korean SoT name) below the icons.
    The Qtenv default is "module name + display name" (dj_fw "DT&E boundary firewall"), so the two overlap.
- Removes floating inspector windows left in the .qtenvrc of the run folder (e.g. a cTextFigure window opened by clicking legend text).
- Sets the log level to WARN (per-packet INFO logs slow the real-time run down by tens of times).

Edits line by line only, so as not to break the QSettings INI format (@Rect(...), %3A, etc.). A running Qtenv of the same network
writes its own values back when it closes, so call this before the run.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

NAME_FORMAT_DISPLAY = 1  # Qtenv SubmoduleNameFormat: 0 module name, 1 "display name", 2 module name + "display name"


def set_keys(path: Path, section: str, values: dict[str, str]) -> None:
    """Changes the value of a key in [section]. A missing key is appended at the end of the section, a missing section at the end of the file."""
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    start = next((i for i, line in enumerate(lines) if line.strip() == f"[{section}]"), None)
    if start is None:
        if lines:
            lines.append("")
        lines.append(f"[{section}]")
        start = len(lines) - 1
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("[")), len(lines))
    pending = dict(values)
    for i in range(start + 1, end):
        key = lines[i].split("=", 1)[0]
        if key in pending:
            lines[i] = f"{key}={pending.pop(key)}"
    lines[end:end] = [f"{k}={v}" for k, v in sorted(pending.items())]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def drop_inspector_windows(path: Path) -> int:
    """Removes [Inspector-N] sections (floating inspector windows). Returns the number of sections removed."""
    if not path.exists():
        return 0
    out, skip, dropped = [], False, 0
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("["):
            skip = bool(re.fullmatch(r"\[Inspector-\d+\]", line.strip()))
            if skip:
                dropped += 1
        if not skip:
            out.append(line)
    path.write_text("\n".join(out).strip("\n") + "\n", encoding="utf-8")
    return dropped


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("network", help="NED network name (e.g. LiveOt)")
    ap.add_argument("--qtenvrc", type=Path, default=Path.home() / ".qtenvrc")
    ap.add_argument("--local", type=Path, help=".qtenvrc in the run folder (deletes the settings of open inspector windows)")
    args = ap.parse_args()
    # INET logs that print every packet down to the bytes (TRACE/INFO) slow the real-time run a lot (2026-11-10: Qtenv 2,000 events/s, Cmdenv kept real time).
    # Keep only warnings and above. Lower it again in the Qtenv settings if detailed logs are needed
    set_keys(args.qtenvrc, "General", {"loglevel": "WARN"})
    set_keys(args.qtenvrc, "InspectorPreferences", {
        f"type2-embedded-{args.network}-submodulenameformat": str(NAME_FORMAT_DISPLAY),
        f"type2-embedded-{args.network}-showlabels": "true",
    })
    if args.local:
        dropped = drop_inspector_windows(args.local)
        if dropped:
            print(f"deleted the settings of {dropped} open inspector windows: {args.local}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
