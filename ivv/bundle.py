"""Evidence bundle: writes and reads the evidence of one test under `<run>/evidence/<test id>/`. Also handles the progress marker file."""
from __future__ import annotations

import dataclasses
import json
import os
import re
import tempfile
from pathlib import Path

from .chain import Chain, Report
from .testdef import TestDef, schedule_key


def _atomic(path: Path, text: str, mode: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        if mode is not None:
            os.chmod(tmp, mode)                       # mkstemp creates the file as 0600. Fix the mode before the rename
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _dump(obj) -> str:
    def default(o):
        if dataclasses.is_dataclass(o) and not isinstance(o, type):
            return dataclasses.asdict(o)
        raise TypeError(f"Value cannot be written as JSON: {type(o).__name__}")
    return json.dumps(obj, ensure_ascii=False, indent=2, default=default)


RESERVED = ("testdef.yaml", "record.json", "verdicts.json", "manifest.json")
_EXTRA_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")


def write(run_dir: Path, td: TestDef, testdef_text: str, record: dict, verdicts: dict, manifest: dict,
          extra: dict[str, str] | None = None) -> Path:
    """extra holds the raw record files used for the verdict ({file name: content}). Only names inside the folder are accepted.

    The folder keeps only the files written this time. Running a test again in the same run folder overwrites the earlier bundle;
    a raw record file left over that this run did not write would look like evidence for this verdict."""
    folder = Path(run_dir) / "evidence" / td.id
    for name in extra or {}:
        if not _EXTRA_NAME.fullmatch(name) or name in RESERVED:
            raise ValueError(f"File name not allowed in an evidence bundle: {name}")
    manifest = {**manifest, "test": td.id, "schedule_key": schedule_key(td), "run": Path(run_dir).name}
    files = {**(extra or {}), "testdef.yaml": testdef_text, "record.json": _dump(record),
             "verdicts.json": _dump(verdicts)}
    last = _dump(manifest)                                       # build everything to write before touching the folder
    (folder / "manifest.json").unlink(missing_ok=True)           # while it is being rewritten, the bundle is not complete
    for name, text in files.items():
        _atomic(folder / name, text)
    for p in folder.iterdir():                                   # files left by the earlier run
        if p.is_file() and p.name not in files:
            p.unlink()
    _atomic(folder / "manifest.json", last)                      # last: the bundle is complete only when this exists
    return folder


def _revive(cls, d: dict):
    names = {f.name for f in dataclasses.fields(cls)}
    return cls(**{k: v for k, v in d.items() if k in names})


def _revive_chain(d: dict) -> Chain:
    d = dict(d)
    rep = d.get("report")
    d["report"] = _revive(Report, rep) if isinstance(rep, dict) else None
    return _revive(Chain, d)


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def read(folder: Path) -> dict:
    folder = Path(folder)
    record = _load(folder / "record.json")
    if isinstance(record.get("chains"), list):
        record["chains"] = [_revive_chain(c) for c in record["chains"]]
    return {"manifest": _load(folder / "manifest.json"), "record": record,
            "verdicts": _load(folder / "verdicts.json")}


def latest(results: Path, test_id: str, key: str) -> Path | None:
    best, best_t = None, None
    for mf in sorted(Path(results).glob(f"*/evidence/{test_id}/manifest.json")):
        try:
            m = _load(mf)
            if m["schedule_key"] != key:
                continue
            fin = float(m["finished_unix"])
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if best_t is None or fin > best_t:
            best, best_t = mf.parent, fin
    return best


def _active_path(runtime: Path) -> Path:
    return Path(runtime) / "ivv" / "active.json"


MARKER_MODE = 0o644                                    # same mode as when the runner claims it (run._claim)


def write_active(runtime: Path, info: dict) -> None:
    _atomic(_active_path(runtime), _dump(info), MARKER_MODE)


def read_active(runtime: Path) -> dict | None:
    try:
        v = _load(_active_path(runtime))
    except (OSError, ValueError):
        return None
    return v if isinstance(v, dict) else None


def _last_path(runtime: Path) -> Path:
    return Path(runtime) / "ivv" / "last.json"


def write_last(runtime: Path, info: dict) -> None:
    """One line the runner leaves when it ends: {"test", "finished_unix", "outcome": ok|refused|failed|stopped, "message"}."""
    _atomic(_last_path(runtime), _dump(info), MARKER_MODE)


def read_last(runtime: Path) -> dict | None:
    try:
        v = _load(_last_path(runtime))
    except (OSError, ValueError):
        return None
    return v if isinstance(v, dict) else None


STALE_TEXT = ("The earlier judgment test {test} stopped without cleaning up. Check that the pointing azimuth error of "
              "flight dynamics (FDS) is 0, then delete the progress marker (runtime/ivv/active.json)")


def alive(pid) -> bool:
    """Is the positive integer pid alive? If no permission to signal it, count it as alive. A finished but unreaped zombie (Z·X) is dead."""
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    try:   # os.kill(pid, 0) also succeeds on a zombie. The state is the first character after the last ')' (the name may contain spaces or parentheses)
        with open(f"/proc/{pid}/stat", "rb") as f:
            state = f.read().rpartition(b")")[2].split()[0]
        return state not in (b"Z", b"X")
    except (OSError, IndexError):   # /proc is missing, hidden, or the process just went away: follow the answer above
        return True


def marker_status(runtime: Path) -> tuple[str, dict | None]:
    """State of the progress marker: ("none", None) | ("live", marker) | ("stale", marker).
    A file that is empty, broken or not an object (marker {}), or a marker whose owner (pid) is missing or dead, is stale."""
    marker = read_active(runtime)
    if marker is None:
        if not _active_path(runtime).exists():
            return "none", None
        marker = {}
    return ("live" if alive(marker.get("pid")) else "stale"), marker


def stale_text(marker: dict | None) -> str:
    return STALE_TEXT.format(test=(marker or {}).get("test", "unknown"))


def clear_active(runtime: Path) -> None:
    try:
        _active_path(runtime).unlink()
    except FileNotFoundError:
        pass
