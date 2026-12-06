"""근거 묶음: 시험 한 번의 근거를 `<run>/evidence/<시험 id>/`에 쓰고 읽는다. 진행 표시 파일도 여기서 다룬다."""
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
            os.chmod(tmp, mode)                       # mkstemp는 0600으로 만든다. 이름을 바꾸기 전에 고친다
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
    """extra는 판정에 쓴 원본 기록 파일들이다({파일 이름: 내용}). 폴더 안의 이름만 받는다.

    폴더에는 이번에 쓴 파일만 남긴다. 같은 실행 폴더에서 시험을 다시 실행하면 앞 실행의 묶음을 덮어쓰는데, 이번 실행이
    만들지 않은 원본 기록 파일이 남으면 그것이 이번 판정의 근거로 보인다."""
    folder = Path(run_dir) / "evidence" / td.id
    for name in extra or {}:
        if not _EXTRA_NAME.fullmatch(name) or name in RESERVED:
            raise ValueError(f"File name not allowed in an evidence bundle: {name}")
    manifest = {**manifest, "test": td.id, "schedule_key": schedule_key(td), "run": Path(run_dir).name}
    files = {**(extra or {}), "testdef.yaml": testdef_text, "record.json": _dump(record),
             "verdicts.json": _dump(verdicts)}
    last = _dump(manifest)                                       # 쓸 내용을 모두 만든 뒤에 폴더를 건드린다
    (folder / "manifest.json").unlink(missing_ok=True)           # 다시 쓰는 동안은 완성된 묶음이 아니다
    for name, text in files.items():
        _atomic(folder / name, text)
    for p in folder.iterdir():                                   # 앞 실행이 남긴 파일
        if p.is_file() and p.name not in files:
            p.unlink()
    _atomic(folder / "manifest.json", last)                      # 마지막: 이게 있어야 완성된 묶음이다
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


MARKER_MODE = 0o644                                    # 실행기가 잡을 때(run._claim)와 같은 권한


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
    """실행기가 끝날 때 남기는 한 줄: {"test", "finished_unix", "outcome": ok|refused|failed|stopped, "message"}."""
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
    """양의 정수 pid가 살아 있는가. 권한이 없어 신호를 못 보내도 산 것으로 친다. 끝났지만 거두지 않은 좀비(Z·X)는 죽은 것이다."""
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    try:   # 좀비에도 os.kill(pid, 0)은 통한다. 상태는 마지막 ')' 뒤 첫 글자(이름에 공백·괄호가 있을 수 있다)
        with open(f"/proc/{pid}/stat", "rb") as f:
            state = f.read().rpartition(b")")[2].split()[0]
        return state not in (b"Z", b"X")
    except (OSError, IndexError):   # /proc이 없거나 가려졌거나 그새 사라졌다: 위의 답을 따른다
        return True


def marker_status(runtime: Path) -> tuple[str, dict | None]:
    """진행 표시의 상태: ("none", None) | ("live", 표시) | ("stale", 표시).
    비었거나 깨졌거나 객체가 아닌 파일(표시는 {}), 주인(pid)이 없거나 죽은 표시는 stale이다."""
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
