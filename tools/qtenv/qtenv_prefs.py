#!/usr/bin/env python3
"""Qtenv 화면 설정을 실행 전에 맞춘다(~/.qtenvrc, [InspectorPreferences]).

    qtenv_prefs.py LiveOt [--qtenvrc PATH] [--local RUN_DIR/.qtenvrc]

- 아이콘 아래 이름을 "표시 이름"(generated.ini의 display-name = SoT 한국어 이름)으로 보인다.
  Qtenv 기본값은 "모듈 이름 + 표시 이름"(dj_fw "DT&E 클러스터 경계 방화벽")이라 둘이 겹쳐 보인다.
- 실행 폴더의 .qtenvrc에 남은 떠 있는 검사 창(예: 범례 글자를 눌러 열린 cTextFigure 창)을 지운다.
- 로그 수준을 WARN으로 둔다(패킷별 INFO 로그는 실시간 실행을 몇십 배 늦춘다).

QSettings INI 형식(@Rect(...), %3A 등)을 깨지 않도록 줄 단위로만 고친다. 같은 네트워크의 Qtenv가 떠 있으면
닫힐 때 자기 값을 다시 쓰므로, 실행 전에 부른다.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

NAME_FORMAT_DISPLAY = 1  # Qtenv SubmoduleNameFormat: 0 모듈 이름, 1 "표시 이름", 2 모듈 이름 + "표시 이름"


def set_keys(path: Path, section: str, values: dict[str, str]) -> None:
    """[section]의 키 값을 바꾼다. 없는 키는 절 끝에, 없는 절은 파일 끝에 덧붙인다."""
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
    """[Inspector-N] 절(떠 있는 검사 창)을 지운다. 반환: 지운 절 수."""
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
    ap.add_argument("network", help="NED 네트워크 이름(예: LiveOt)")
    ap.add_argument("--qtenvrc", type=Path, default=Path.home() / ".qtenvrc")
    ap.add_argument("--local", type=Path, help="실행 폴더의 .qtenvrc(열린 검사 창 설정을 삭제한다)")
    args = ap.parse_args()
    # 패킷마다 바이트까지 찍는 INET 로그(TRACE/INFO)는 실시간 실행을 크게 늦춘다(2026-11-10: Qtenv 2천 이벤트/s, Cmdenv는 실시간 유지).
    # 경고 이상만 남긴다. 자세한 로그가 필요하면 Qtenv 설정에서 다시 낮춘다
    set_keys(args.qtenvrc, "General", {"loglevel": "WARN"})
    set_keys(args.qtenvrc, "InspectorPreferences", {
        f"type2-embedded-{args.network}-submodulenameformat": str(NAME_FORMAT_DISPLAY),
        f"type2-embedded-{args.network}-showlabels": "true",
    })
    if args.local:
        dropped = drop_inspector_windows(args.local)
        if dropped:
            print(f"열린 검사 창 {dropped}개 설정을 삭제했다: {args.local}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
