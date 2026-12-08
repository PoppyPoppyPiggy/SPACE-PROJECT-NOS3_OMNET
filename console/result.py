"""Builds the result fields: adds policy context on top of conns.py, which only knows evidence, so every action result
comes out in the same five fields (result, location, flow, evidence, meaning).

The result sentence is only as strong as the evidence: 'blocked' only when there is a drop record; with just no response it is
'not checked'. Returns "what just happened" as a sentence a person reads, not a number.
"""

# splits the result strings from conns.ConnLog.rows() into three groups.
# pass: went through the firewall and reached the receiver. refused means the receiver rejected with RST, but
#       the firewall did not block it, so it is a pass.
_PASSED = {"connected", "answered", "reached", "refused"}
# blocked: the one the firewall dropped.
_BLOCKED = {"blocked"}
# everything else (no response, waiting for response, reply from a device on the path, unreachable) and unknown values are not checked.


def outcome(result: str) -> str:
    """Turns a conns result string into a result a person reads.

    Pass | Blocked | Not checked. Unknown values do not raise; they fall back to 'not checked'.
    """
    if result in _PASSED:
        return "Pass"
    if result in _BLOCKED:
        return "Blocked"
    return "Not checked"


# the 'not checked' state in plain words. States "why it is not known yet", not a drop record.
_INCONCLUSIVE_WORDS = {
    "no-reply": "No response",
    "waiting": "Awaiting response",
    "unreachable": "Unreachable",
    "hops": "A transit device replied",
}


def _proto(row) -> str:
    """L4 and port as 'TCP 443'. Does not break if one side is missing."""
    l4 = (row.get("l4") or "").upper()
    port = row.get("port")
    if l4 and port:
        return f"{l4} {port}"
    if l4:
        return l4
    return str(port) if port else ""


def flow_meaning(flow_info, principles, is_block):
    """The 'meaning' line of a flow. A blocked flow leads with the principle name (explain.principles[p].name),
    falling back to why. An allowed flow uses why. The server fills it from explain in advance and stores it in the flow.

    flow_info: explain["flows"][id] = {stage, p?, why?} or None.
    principles: explain["principles"] = {number → {name, plain}}.
    """
    info = flow_info or {}
    if is_block:
        p = info.get("p")
        name = (principles or {}).get(p, {}).get("name") if p else None
        return name or info.get("why")
    return info.get("why")


def result_fields(row, flow, labels) -> dict:
    """Builds one connection into the same five fields: result, location, flow, evidence, meaning.

    row: one conns.rows() row (dst_ip, l4, port, result, fw, reason, sites). There is no src_ip.
    flow: the matching policy flow (id, src_label, dst_label, kind, meaning…) or None. The flow carries 'meaning'.
    labels: {"fw": {id→name}, "ip": {ip→node name}, "site": {observation point key→name}}. Without "site" the observation point key is used as is.
    """
    r = row.get("result")
    oc = outcome(r)
    fw_labels = (labels or {}).get("fw", {})
    ip_labels = (labels or {}).get("ip", {})

    # location: firewall name only when blocked (falls back to the raw ID without a label).
    where = None
    if oc == "Blocked":
        fw = row.get("fw")
        where = fw_labels.get(fw, fw)

    # flow: the name if there is a policy flow, otherwise only the destination (the caller knows the source).
    proto = _proto(row)
    if flow:
        head = f'{flow.get("id")} · {flow.get("src_label")} → {flow.get("dst_label")}'
        flow_str = f"{head} · {proto}" if proto else head
    else:
        dst = ip_labels.get(row.get("dst_ip"), row.get("dst_ip"))
        flow_str = f"{dst} · {proto}" if proto else str(dst)

    # evidence: only as strong as the result. 'drop record' only when there is a drop record.
    if oc == "Blocked":
        evidence = f'Drop record: {row.get("reason")}'
    elif oc == "Pass":
        site_names = labels.get("site", {})
        sites = [site_names.get(s, s) for s in row.get("sites") or []]
        evidence = f'Observed at {", ".join(sites)}' if sites else "Reply received"
    else:
        evidence = _INCONCLUSIVE_WORDS.get(r, "Not checked")

    # meaning: the one line the flow carries (the server fills it from explain). None without a flow.
    meaning = flow.get("meaning") if flow else None

    return {"outcome": oc, "where": where, "flow": flow_str,
            "evidence": evidence, "meaning": meaning,
            "flow_id": flow.get("id") if flow else None}


def match_flow(row, flows, bindings):
    """Finds the policy flow matching a connection (dst_ip, l4, port). None if there is none.

    bindings resolve the flow's destination node (dst) to an IP to match the connection's dst_ip; proto and port are checked too.
    If the connection row has a source node (src, the node that sent this connection), narrow by it first — this tells apart
    different flows with the same destination and port (e.g. N5, N15). If several remain or src is unknown, decide by result:
    a blocked connection matches a blocked flow, a passed connection an allowed flow. This keeps an allowed flow's meaning
    off a blocked connection, and a business flow's meaning off an attacker connection.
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
            return None   # src is known but there is no flow from that source → do not borrow a flow from another source (no flow)
        cands = by_src
    want = {"Blocked": "block", "Pass": "allow"}.get(outcome(row.get("result")))
    if want:
        for f in cands:
            if f.get("kind") == want:
                return f
    return cands[0]


def attach_fields(rows, flows, labels, bindings):
    """Returns each connection row with the five fields (fields) added. Existing fields are kept.

    'meaning' is carried by the flow (each item of flows) in advance (server.Model.result_flows fills it with flow_meaning).
    """
    out = []
    for row in rows:
        flow = match_flow(row, flows, bindings)
        out.append({**row, "fields": result_fields(row, flow, labels)})
    return out
