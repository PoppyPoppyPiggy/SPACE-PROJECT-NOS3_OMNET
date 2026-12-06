"""결과 칸 조립: 증거만 아는 conns.py 위에 정책 맥락을 더해, 모든 행동 결과를
같은 다섯 칸(결과·위치·흐름·근거·의미)으로 낸다.

결과 문장은 근거만큼만 세게 쓴다: 차단 기록이 있을 때만 '차단', 응답이 없을 뿐이면
'확인 안 됨'. 숫자가 아니라 "방금 무슨 일"을 사람이 읽을 문장으로 돌려준다.
"""

# conns.ConnLog.rows()가 내는 result 문자열을 세 묶음으로 가른다.
# 통과: 방화벽을 지나 수신 측에 도달. refused는 수신 측이 RST로 거부했으나
#       방화벽은 막지 않았으므로 통과다.
_PASSED = {"connected", "answered", "reached", "refused"}
# 차단: 방화벽이 막은 하나.
_BLOCKED = {"blocked"}
# 그 밖(응답 없음·응답 대기·경유 장비 응답·도달 불가)과 모르는 값은 확인 안 됨.


def outcome(result: str) -> str:
    """conns의 result 문자열을 사람이 읽는 결과로 옮긴다.

    통과 | 차단 | 확인 안 됨. 모르는 값은 터지지 않고 '확인 안 됨'으로 떨어진다.
    """
    if result in _PASSED:
        return "통과"
    if result in _BLOCKED:
        return "차단"
    return "확인 안 됨"


# '확인 안 됨' 상태를 사람 말로. 차단 기록이 아니라 "왜 아직 모르는지"를 적는다.
_INCONCLUSIVE_WORDS = {
    "no-reply": "No response",
    "waiting": "Awaiting response",
    "unreachable": "Unreachable",
    "hops": "A transit device replied",
}


def _proto(row) -> str:
    """L4·포트를 'TCP 443'처럼. 한쪽이 없어도 깨지지 않는다."""
    l4 = (row.get("l4") or "").upper()
    port = row.get("port")
    if l4 and port:
        return f"{l4} {port}"
    if l4:
        return l4
    return str(port) if port else ""


def flow_meaning(flow_info, principles, is_block):
    """흐름의 '의미' 한 줄. 차단 흐름은 원칙 이름을 앞세우고(explain.principles[p].name),
    없으면 why로 떨어진다. 허용 흐름은 why. 서버가 explain으로 미리 풀어 흐름에 담는다.

    flow_info: explain["flows"][id] = {stage, p?, why?} 또는 None.
    principles: explain["principles"] = {번호 → {name, plain}}.
    """
    info = flow_info or {}
    if is_block:
        p = info.get("p")
        name = (principles or {}).get(p, {}).get("name") if p else None
        return name or info.get("why")
    return info.get("why")


def result_fields(row, flow, labels) -> dict:
    """한 연결을 같은 다섯 칸으로 조립한다: 결과·위치·흐름·근거·의미.

    row: conns.rows() 한 줄(dst_ip·l4·port·result·fw·reason·sites). src_ip는 없다.
    flow: 맞는 정책 흐름(id·src_label·dst_label·kind·meaning…) 또는 None. '의미'는 흐름이 담아 온다.
    labels: {"fw": {id→이름}, "ip": {ip→노드 이름}, "site": {관측점 키→이름}}. "site"가 없으면 관측점 키를 그대로 쓴다.
    """
    r = row.get("result")
    oc = outcome(r)
    fw_labels = (labels or {}).get("fw", {})
    ip_labels = (labels or {}).get("ip", {})

    # 위치: 차단일 때만 방화벽 이름(라벨 없으면 원 ID로 떨어짐).
    where = None
    if oc == "차단":
        fw = row.get("fw")
        where = fw_labels.get(fw, fw)

    # 흐름: 정책 흐름이 있으면 이름으로, 없으면 도착점만(출발은 호출자가 안다).
    proto = _proto(row)
    if flow:
        head = f'{flow.get("id")} · {flow.get("src_label")} → {flow.get("dst_label")}'
        flow_str = f"{head} · {proto}" if proto else head
    else:
        dst = ip_labels.get(row.get("dst_ip"), row.get("dst_ip"))
        flow_str = f"{dst} · {proto}" if proto else str(dst)

    # 근거: 결과만큼만 세게. 차단 기록이 있을 때만 '차단 기록'.
    if oc == "차단":
        evidence = f'Drop record: {row.get("reason")}'
    elif oc == "통과":
        site_names = labels.get("site", {})
        sites = [site_names.get(s, s) for s in row.get("sites") or []]
        evidence = f'Observed at {", ".join(sites)}' if sites else "Reply received"
    else:
        evidence = _INCONCLUSIVE_WORDS.get(r, "Not checked")

    # 의미: 흐름이 미리 담아 온 한 줄(서버가 explain으로 푼다). 흐름이 없으면 없음.
    meaning = flow.get("meaning") if flow else None

    return {"outcome": oc, "where": where, "flow": flow_str,
            "evidence": evidence, "meaning": meaning,
            "flow_id": flow.get("id") if flow else None}


def match_flow(row, flows, bindings):
    """연결(dst_ip·l4·port)에 맞는 정책 흐름을 찾는다. 없으면 None.

    bindings로 흐름의 도착 노드(dst)를 IP로 풀어 연결의 dst_ip와 맞추고, proto·port도 본다.
    연결 행에 출발 노드(src)가 있으면(이 연결을 보낸 노드) 그걸로 먼저 좁힌다 — 같은 도착·포트의
    서로 다른 흐름(예: N5·N15)을 가린다. 그래도 여럿이거나 src를 모르면 결과로 가른다:
    차단된 연결은 차단 흐름에, 통과한 연결은 허용 흐름에 맞춘다. 그래야 차단된 연결에
    허용 흐름의 의미가, 공격자 연결에 업무 흐름의 의미가 잘못 붙지 않는다.
    """
    dst_ip, l4, port = row.get("dst_ip"), row.get("l4"), row.get("port")
    cands = [f for f in flows if bindings.get(f.get("dst")) == dst_ip
             and f.get("proto") == l4 and f.get("port") == port]
    if not cands:
        return None
    src = row.get("src")
    if src:
        by_src = [f for f in cands if f.get("src") == src]
        if not by_src:
            return None   # src를 아는데 그 출발지의 흐름이 없다 → 엉뚱한 출발지 흐름을 빌리지 않는다(흐름 없음)
        cands = by_src
    want = {"차단": "block", "통과": "allow"}.get(outcome(row.get("result")))
    if want:
        for f in cands:
            if f.get("kind") == want:
                return f
    return cands[0]


def attach_fields(rows, flows, labels, bindings):
    """각 연결 행에 다섯 칸(fields)을 더해 돌려준다. 기존 칸은 그대로 둔다.

    '의미'는 흐름(flows의 각 항목)이 미리 담아 온다(server.Model.result_flows가 flow_meaning으로 푼다).
    """
    out = []
    for row in rows:
        flow = match_flow(row, flows, bindings)
        out.append({**row, "fields": result_fields(row, flow, labels)})
    return out
