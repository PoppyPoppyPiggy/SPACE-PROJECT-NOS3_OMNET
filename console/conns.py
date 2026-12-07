"""Outgoing connections of a node and their results (next to the console shell and as 'outgoing connections' in node details).

Judged only from packets seen in observation-point pcaps and from firewall drop logs. The policy table (what should pass or be blocked) is not used.
It only shows, as evidence, what happened in the network to what the user tried in the shell.

One connection = (source address, destination address, L4, destination port). Repeated sends to the same place and port are merged into one row.
UDP ports 33434–33534 used by traceroute are folded into one row.

The result is the latest event. An answer, refusal, drop or error notice becomes the result. At equal times the result
comes after the attempt (the row ends as 'blocked' even if the firewall drop record is read before the observation-point record).
A new attempt (TCP SYN, UDP, ping) waits REPLY_WAIT_S for an answer. Meanwhile the earlier attempt's result stays shown
(so a connection that reconnects every second, such as flight dynamics → antenna controller, does not flicker to 'no response'); with no earlier result
it is 'waiting for response'. If no answer comes after the wait, it is 'no response'."""

TCP, UDP, ICMP = 6, 17, 1
L4_NAME = {TCP: "tcp", UDP: "udp", ICMP: "icmp"}
TRACEROUTE_PORTS = range(33434, 33535)
ECHO_REPLY, UNREACHABLE, ECHO_REQUEST, TIME_EXCEEDED = 0, 3, 8, 11
ATTEMPT, OUTCOME = 0, 1      # order when the time is the same
REPLY_WAIT_S = 3.0           # simulation time a new attempt waits for an answer (longer than two 1 s TCP SYN retransmissions)


def port_key(l4: str, port):
    """Port that groups connections. ping has no port, and traceroute ports are folded into one."""
    if l4 == "icmp":
        return None
    if l4 == "udp" and port in TRACEROUTE_PORTS:
        return "traceroute"
    return port


class ConnLog:
    def __init__(self, per_src: int = 40, total: int = 4000):
        self.per_src, self.total = per_src, total
        self.conns: dict[tuple, dict] = {}

    # ------------------------------------------------------------------ incoming

    def packet(self, t: float, site: str, d: dict) -> tuple | None:
        """One packet first seen at an observation point (dissect result). Returns: (connection key, whether the packet came from the sender) or None."""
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
        if back is not None and not syn:               # what the receiving side of the connection sent back from that port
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
        c = self._get(key, t, create=syn or l4 == "udp")   # TCP segments whose start was not seen do not make a row
        if c is None:
            return None
        self._forward(c, t, site)
        if syn or l4 == "udp":
            self._event(c, t, ATTEMPT, "no-reply")
        return key, True

    def seen(self, key: tuple, site: str) -> None:
        """A packet already counted also passed another observation point."""
        c = self.conns.get(key)
        if c is not None and site not in c["sites"]:
            c["sites"].append(site)

    def drop(self, t: float, fw: str, src: str, dst: str, ipproto: int, sport: int, dport: int, reason: str) -> None:
        """One firewall drop record."""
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
        if src == c["dst_ip"]:                            # the receiving side reported it directly: arrived, but no program is listening
            self._event(c, t, OUTCOME, "reached" if c["port"] == "traceroute" else "refused")
        elif kind == TIME_EXCEEDED:                       # a device on the path answered (traceroute)
            if src not in c["hops"]:
                c["hops"].append(src)
            self._event(c, t, OUTCOME, "hops")
        else:
            self._event(c, t, OUTCOME, "unreachable")
        return key, False

    # ------------------------------------------------------------------ outgoing

    def rows(self, src_ip: str, now: float) -> list[dict]:
        """Outgoing connections of this address, latest first. now is the simulation time (stays correct when the console restarts and reads the pcap from the start)."""
        mine = sorted((c for c in self.conns.values() if c["src_ip"] == src_ip), key=lambda c: -c["last_t"])
        out = []
        for c in mine:
            result, fw, reason = c["result"], c["fw"], c["reason"]
            t, rank = c["at"]
            if rank == ATTEMPT and now - t < REPLY_WAIT_S:   # a new attempt is still waiting for an answer
                result, fw, reason = c["before"] or ("waiting", None, None)
            out.append({"dst_ip": c["dst_ip"], "l4": c["l4"], "port": c["port"], "sent": c["sent"], "recv": c["recv"],
                        "result": result, "fw": fw, "reason": reason, "sites": list(c["sites"]),
                        "hops": list(c["hops"]), "first_t": round(c["first_t"], 3), "last_t": round(c["last_t"], 3),
                        "age_s": round(max(0.0, now - c["last_t"]), 1)})
        return out

    # ------------------------------------------------------------------ internal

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
        """Remove old rows. The row just made (keep) is not removed: a drop record read late can have the earliest time."""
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
            if rank == ATTEMPT and c["at"][1] == OUTCOME:   # earlier result to show while a new attempt waits for an answer
                c["before"] = (c["result"], c["fw"], c["reason"])
            c["at"], c["result"], c["fw"], c["reason"] = (t, rank), result, fw, reason
