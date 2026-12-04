"""노드의 발신 연결과 그 결과(콘솔 셸 옆과 노드 상세의 '발신 연결').

관측점 pcap에서 본 패킷과 방화벽 차단 로그만 보고 판단한다. 정책표(무엇이 허용·차단이어야 하는지)는 보지 않는다.
사용자가 셸에서 직접 해 본 일이 망 안에서 어떻게 됐는지만 증거로 보여 준다.

연결 하나 = (보낸 주소, 받는 주소, L4, 받는 포트). 같은 곳 같은 포트로 여러 번 보내면 한 줄로 모은다.
경로 추적(traceroute)이 쓰는 UDP 포트 33434–33534는 한 줄로 접는다.

결과는 가장 늦게 일어난 일로 정한다. 답·거절·차단·오류 알림이 오면 그것이 결과가 된다. 시각이 같으면 결과가
시도보다 뒤다(방화벽 차단 기록이 관측점 기록보다 먼저 읽혀도 '차단'으로 끝난다).
새 시도(TCP SYN, UDP, ping)는 REPLY_WAIT_S 동안 답을 기다린다. 그동안은 앞 시도의 결과를 그대로 보이고
(1초마다 새로 연결하는 비행역학 → 안테나 제어기 같은 연결이 '응답 없음'으로 깜빡이지 않게), 앞 결과가 없으면
'응답 대기'다. 기다린 뒤에도 응답이 없으면 '응답 없음'이다."""

TCP, UDP, ICMP = 6, 17, 1
L4_NAME = {TCP: "tcp", UDP: "udp", ICMP: "icmp"}
TRACEROUTE_PORTS = range(33434, 33535)
ECHO_REPLY, UNREACHABLE, ECHO_REQUEST, TIME_EXCEEDED = 0, 3, 8, 11
ATTEMPT, OUTCOME = 0, 1      # 같은 시각일 때의 순서
REPLY_WAIT_S = 3.0           # 새 시도가 답을 기다리는 시뮬레이션 시간(TCP SYN 재전송 1초를 두 번 넘긴다)


def port_key(l4: str, port):
    """연결을 묶는 포트. ping은 포트가 없고, 경로 추적 포트는 하나로 접는다."""
    if l4 == "icmp":
        return None
    if l4 == "udp" and port in TRACEROUTE_PORTS:
        return "traceroute"
    return port


class ConnLog:
    def __init__(self, per_src: int = 40, total: int = 4000):
        self.per_src, self.total = per_src, total
        self.conns: dict[tuple, dict] = {}

    # ------------------------------------------------------------------ 들어오는 것

    def packet(self, t: float, site: str, d: dict) -> tuple | None:
        """관측점에서 처음 본 패킷 하나(dissect 결과). 돌려주는 것: (연결 키, 보낸 쪽에서 온 패킷인가) 또는 None."""
        l4 = L4_NAME.get(d.get("ipproto"))
        src, dst = d.get("src"), d.get("dst")
        if not l4 or not src or not dst or d.get("frag_offset"):
            return None
        if l4 == "icmp":
            return self._icmp(t, site, d)
        flags = d.get("flags") or []
        syn = l4 == "tcp" and "SYN" in flags and "ACK" not in flags
        back_key = (dst, src, l4, port_key(l4, d.get("sport")))
        back = self.conns.get(back_key)
        if back is not None and not syn:               # 연결의 받는 쪽이 그 포트에서 돌려보낸 것
            self._touch(back, t)
            back["recv"] += 1
            if l4 == "udp":
                self._event(back, t, OUTCOME, "answered")
            elif "RST" in flags:
                self._event(back, t, OUTCOME, "refused")
            elif "SYN" in flags:
                self._event(back, t, OUTCOME, "connected")
            return back_key, False
        key = (src, dst, l4, port_key(l4, d.get("dport")))
        c = self._get(key, t, create=syn or l4 == "udp")   # 시작을 못 본 TCP 조각으로는 줄을 만들지 않는다
        if c is None:
            return None
        self._forward(c, t, site)
        if syn or l4 == "udp":
            self._event(c, t, ATTEMPT, "no-reply")
        return key, True

    def seen(self, key: tuple, site: str) -> None:
        """이미 센 패킷이 다른 관측점도 지났다."""
        c = self.conns.get(key)
        if c is not None and site not in c["sites"]:
            c["sites"].append(site)

    def drop(self, t: float, fw: str, src: str, dst: str, ipproto: int, sport: int, dport: int, reason: str) -> None:
        """방화벽 차단 기록 한 줄."""
        l4 = L4_NAME.get(ipproto)
        if not l4:
            return
        back_key = (dst, src, l4, port_key(l4, sport))
        key = back_key if l4 != "icmp" and back_key in self.conns else (src, dst, l4, port_key(l4, dport))
        c = self._get(key, t, create=True)
        self._touch(c, t)
        self._event(c, t, OUTCOME, "blocked", fw=fw, reason=reason)

    def _icmp(self, t: float, site: str, d: dict) -> tuple | None:
        kind, src, dst = d.get("icmp_type"), d["src"], d["dst"]
        if kind == ECHO_REQUEST:
            key = (src, dst, "icmp", None)
            c = self._get(key, t, create=True)
            self._forward(c, t, site)
            self._event(c, t, ATTEMPT, "no-reply")
            return key, True
        if kind == ECHO_REPLY:
            key = (dst, src, "icmp", None)
            c = self.conns.get(key)
            if c is None:
                return None
            self._touch(c, t)
            c["recv"] += 1
            self._event(c, t, OUTCOME, "answered")
            return key, False
        inner = d.get("inner")
        l4 = L4_NAME.get(inner.get("ipproto")) if inner else None
        if kind not in (UNREACHABLE, TIME_EXCEEDED) or not l4:
            return None
        key = (inner["src"], inner["dst"], l4, port_key(l4, inner.get("dport")))
        c = self.conns.get(key)
        if c is None:
            return None
        self._touch(c, t)
        if src == c["dst_ip"]:                            # 받는 쪽이 직접 알려 왔다: 닿았지만 받는 프로그램이 없다
            self._event(c, t, OUTCOME, "reached" if c["port"] == "traceroute" else "refused")
        elif kind == TIME_EXCEEDED:                       # 가는 길의 장비가 답했다(경로 추적)
            if src not in c["hops"]:
                c["hops"].append(src)
            self._event(c, t, OUTCOME, "hops")
        else:
            self._event(c, t, OUTCOME, "unreachable")
        return key, False

    # ------------------------------------------------------------------ 내보내는 것

    def rows(self, src_ip: str, now: float) -> list[dict]:
        """이 주소의 발신 연결, 최근 것부터. now는 시뮬레이션 시각이다(콘솔을 다시 켜 pcap을 처음부터 읽어도 맞다)."""
        mine = sorted((c for c in self.conns.values() if c["src_ip"] == src_ip), key=lambda c: -c["last_t"])
        out = []
        for c in mine:
            result, fw, reason = c["result"], c["fw"], c["reason"]
            t, rank = c["at"]
            if rank == ATTEMPT and now - t < REPLY_WAIT_S:   # 새 시도가 아직 답을 기다린다
                result, fw, reason = c["before"] or ("waiting", None, None)
            out.append({"dst_ip": c["dst_ip"], "l4": c["l4"], "port": c["port"], "sent": c["sent"], "recv": c["recv"],
                        "result": result, "fw": fw, "reason": reason, "sites": list(c["sites"]),
                        "hops": list(c["hops"]), "first_t": round(c["first_t"], 3), "last_t": round(c["last_t"], 3),
                        "age_s": round(max(0.0, now - c["last_t"]), 1)})
        return out

    # ------------------------------------------------------------------ 안쪽

    def _get(self, key: tuple, t: float, create: bool) -> dict | None:
        c = self.conns.get(key)
        if c is None and create:
            c = {"src_ip": key[0], "dst_ip": key[1], "l4": key[2], "port": key[3], "sent": 0, "recv": 0,
                 "result": "no-reply", "fw": None, "reason": None, "sites": [], "hops": [],
                 "first_t": t, "last_t": t, "at": (float("-inf"), -1), "before": None}
            self.conns[key] = c
            self._trim(key[0], keep=key)
        return c

    def _trim(self, src_ip: str, keep: tuple) -> None:
        """오래된 줄을 지운다. 방금 만든 줄(keep)은 지우지 않는다: 늦게 읽힌 차단 기록은 시각이 가장 이를 수 있다."""
        mine = [k for k, c in self.conns.items() if c["src_ip"] == src_ip and k != keep]
        if len(mine) >= self.per_src:
            del self.conns[min(mine, key=lambda k: self.conns[k]["last_t"])]
        if len(self.conns) > self.total:
            old = sorted((k for k in self.conns if k != keep), key=lambda k: self.conns[k]["last_t"])
            for k in old[: self.total // 10]:
                del self.conns[k]

    @staticmethod
    def _touch(c: dict, t: float) -> None:
        c["first_t"], c["last_t"] = min(c["first_t"], t), max(c["last_t"], t)

    def _forward(self, c: dict, t: float, site: str) -> None:
        self._touch(c, t)
        c["sent"] += 1
        if site not in c["sites"]:
            c["sites"].append(site)

    @staticmethod
    def _event(c: dict, t: float, rank: int, result: str, fw: str | None = None, reason: str | None = None) -> None:
        if (t, rank) >= c["at"]:
            if rank == ATTEMPT and c["at"][1] == OUTCOME:   # 새 시도가 답을 기다리는 동안 보일 앞 결과
                c["before"] = (c["result"], c["fw"], c["reason"])
            c["at"], c["result"], c["fw"], c["reason"] = (t, rank), result, fw, reason
