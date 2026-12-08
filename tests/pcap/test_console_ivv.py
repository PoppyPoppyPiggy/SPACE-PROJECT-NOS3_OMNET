"""Scenario tab screen data assembly (console/ivv_view.py): source selection, view filtering, /api/ivv body."""
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "console"))
import ivv_view  # noqa: E402
from ivv import bundle, chain, judge, testdef  # noqa: E402


def test_operator_view_hides_simulator_columns():
    c = chain.Chain(1, "CFS_RADIO CF_NOOP", 1120.0, 1130.0, True, sent=1120.3, rf=1120.5, sat_rx=1120.6, proc=1120.7)
    op = ivv_view.filter_chains([c], "operator")[0]
    assert (op["sat_rx"], op["proc"], op["hidden"]) == (None, None, ["sat_rx", "proc"])
    an = ivv_view.filter_chains([c], "analyst")[0]
    assert (an["sat_rx"], an["hidden"]) == (1120.6, [])
    assert ivv_view.filter_chains([c], "developer") == []


def test_operator_view_masks_withheld_flag():
    c = chain.Chain(1, "CFS_RADIO CF_NOOP", 1120.0, 1130.0, True, sent=1120.3, proc_withheld=True, proc_cause="clock")
    assert ivv_view.filter_chains([c], "operator")[0]["proc_withheld"] is False
    assert ivv_view.filter_chains([c], "operator")[0]["proc_cause"] is None
    assert ivv_view.filter_chains([c], "analyst")[0]["proc_withheld"] is True
    assert ivv_view.filter_chains([c], "analyst")[0]["proc_cause"] == "clock"
    assert c.proc_withheld is True                                   # the original is not touched


def test_same_pass_uses_tolerances():
    crit = testdef.Criteria()
    assert ivv_view.same_pass({"max_el": 64.3, "length_s": 578}, {"max_el": 64.0, "length_s": 575}, crit)
    assert not ivv_view.same_pass({"max_el": 64.3, "length_s": 578}, {"max_el": 63.5, "length_s": 578}, crit)
    assert not ivv_view.same_pass(None, {"max_el": 64.3, "length_s": 578}, crit)
    assert not ivv_view.same_pass({"max_el": 64.3}, {"max_el": 64.3, "length_s": 578}, crit)


def test_live_marker_of_this_run_beats_older_bundles(tmp_path):
    td = testdef.load(REPO / "ivv/tests/T-0117.yaml")
    results, runtime = tmp_path / "results", tmp_path / "runtime"
    bundle.write(results / "old", td, "", {"chains": [], "tm": None}, {}, {"finished_unix": 1.0})
    bundle.write_active(runtime, {"test": "T-0117", "run": "now", "pid": os.getpid()})
    assert ivv_view.pick_source("T-0117", results / "now", results, runtime, td)[0] == "live"
    assert ivv_view.pick_source("T-0117", results / "other", results, runtime, td)[0] == "bundle"   # ignore another run's progress marker
    bundle.clear_active(runtime)
    assert ivv_view.pick_source("T-0116", results / "now", results, runtime,
                                testdef.load(REPO / "ivv/tests/T-0116.yaml"))[0] == "none"


def test_pick_source_prefers_this_runs_bundle_and_reports_folder(tmp_path):
    td = testdef.load(REPO / "ivv/tests/T-0116.yaml")
    results, runtime = tmp_path / "results", tmp_path / "runtime"
    bundle.write(results / "old", td, "", {"chains": [], "tm": None}, {}, {"finished_unix": 9.0})
    bundle.write(results / "now", td, "", {"chains": [], "tm": None}, {}, {"finished_unix": 1.0})
    src, data = ivv_view.pick_source("T-0116", results / "now", results, runtime, td)
    assert src == "bundle" and data["manifest"]["run"] == "now"
    assert Path(data["folder"]) == results / "now" / "evidence" / "T-0116"


def test_live_record_uses_link_monitor_chains():
    td = testdef.load(REPO / "ivv/tests/T-0116.yaml")
    class Link:   # only what LinkMonitor uses
        tm_log = []
        def command_chains(self):
            return [{"t": 1120.3, "name": "CF CF_NOOP", "mid": 1, "fc": 0, "via": "operator",
                     "hops": {"O7@jn_sup": 1120.3, "C1@jn_ctl": 1120.4, "S3@space": 1120.5, "S3@sat": 1120.6}}]
    reports = [{"t": 1119.0, "packet": "CF CF_HKPACKET", "seq": 1, "values": {"CMDCOUNTER": 4, "ERRCOUNTER": 0}},
               {"t": 1121.4, "packet": "CF CF_HKPACKET", "seq": 2, "values": {"CMDCOUNTER": 5, "ERRCOUNTER": 0}}]
    rec = ivv_view.live_record(td, Link(), lambda log, pk: reports, 1000.0, 1578.0, 1030.0)
    assert rec["chains"][0].report.kind == "ok" and rec["chains"][0].sat_rx == 1120.6
    assert rec["tm"]["received"] == 2


def test_payload_offers_read_settings_and_uses_last_reading():
    td = testdef.load(REPO / "ivv/tests/T-0117.yaml")
    p = ivv_view.payload(td, "operator", "none", None, None, 0.0, [],
                         settings={"read_unix": 5.0, "pointing_bias_deg": 3.0},
                         profile={"pointing_bias_deg": 0.0, "tm_enable_el_deg": 8.0})
    assert p["can_read_settings"] is True and p["mismatch"]["ot"]["label"] == "Mismatch"


DT_READ = {"label": "Match", "note": "The business servers are placeholders, so the hashes recorded in the DB are compared instead of the files", "rows": [
    {"point": "approval", "what": "Approved file", "ref": "h1", "seen": None, "role": "baseline"},
    {"point": "ops", "what": "Release manifest", "ref": "m1", "seen": "m1"}]}


def test_without_a_test_record_the_dt_box_is_the_last_db_reading():
    td = testdef.load(REPO / "ivv/tests/T-0117.yaml")
    p = ivv_view.payload(td, "developer", "none", None, None, 0.0, [], dt=DT_READ)
    assert p["mismatch"]["dt"] == DT_READ
    p = ivv_view.payload(td, "developer", "none", None, None, 0.0, [], dt=None)
    assert p["mismatch"]["dt"] == {"label": "Not checked", "rows": [], "note": "Not read yet"}
    assert p["mismatch"]["ot"] == {"label": "Not checked", "rows": [], "note": "Pre-pass settings not read yet"}


def test_an_unread_profile_is_not_reported_as_missing():
    td = testdef.load(REPO / "ivv/tests/T-0117.yaml")
    reading = {"read_unix": 5.0, "pointing_bias_deg": 3.0}
    p = ivv_view.payload(td, "operator", "none", None, None, 0.0, [], settings=reading, profile=None, ledger_read=False)
    assert p["mismatch"]["ot"]["note"] == "Approved mission profile not read yet" and p["mismatch"]["ot"]["profile_unread"] is True
    p = ivv_view.payload(td, "operator", "none", None, None, 0.0, [], settings=reading, profile=None)
    assert p["mismatch"]["ot"]["note"] == "No approved mission profile in the DB" and "profile_unread" not in p["mismatch"]["ot"]


def test_a_bundle_keeps_the_dt_box_its_test_recorded(tmp_path):
    # comparison records of past tests are not replaced with values read from the DB now
    td = testdef.load(REPO / "ivv/tests/T-0116.yaml")
    recorded = {"label": "Mismatch", "rows": [{"point": "ops", "what": "Release manifest", "ref": "m1", "seen": "m9"}], "note": None}
    folder = bundle.write(tmp_path / "r1", td, "", {"chains": [], "tm": None}, {},
                          {"finished_unix": 1.0, "mismatch": {"dt": recorded, "ot": {"label": "Not checked", "rows": []}}})
    data = bundle.read(folder)
    data["folder"] = folder
    p = ivv_view.payload(td, "analyst", "bundle", data, None, 0.0, [], run="r1", dt=DT_READ)
    assert p["mismatch"]["dt"] == recorded


def test_stale_marker_is_not_live_in_pick_source(tmp_path):
    td = testdef.load(REPO / "ivv/tests/T-0117.yaml")
    results, runtime = tmp_path / "results", tmp_path / "runtime"
    bundle.write_active(runtime, {"test": "T-0117", "run": "now", "pid": 2 ** 22 + 12345})
    assert ivv_view.pick_source("T-0117", results / "now", results, runtime, td)[0] == "none"
    assert bundle.marker_status(runtime)[0] == "stale"


def _chains(td, sent, with_report=True):
    out = []
    for p in td.schedule:
        out.append(chain.Chain(p.index, p.command, 1000.0, 1010.0, False, sent=sent, rf=sent + .2, sat_rx=sent + .3,
                               report=chain.Report("ok", sent + 1.4, "x") if with_report else None))
    return out


def test_payload_from_bundle_takes_recorded_verdicts(tmp_path):
    td = testdef.load(REPO / "ivv/tests/T-0116.yaml")
    recorded = {"operator": {"commands": [{"label": "Match", "rule": 6, "text": "Record", "metric": None}], "state": None}}
    folder = bundle.write(tmp_path / "r1", td, "", {"chains": _chains(td, 1120.0), "tm": {"received": 3},
                                                    "classes": {"auto": [{"t": 1}], "unplanned": []}},
                          recorded, {"finished_unix": 1.0, "pass": {"max_el": 64.0, "length_s": 578},
                                     "pcaps": [{"file": "a.pcap"}], "mismatch": {"dt": {"label": "Match", "rows": [], "note": "n"},
                                                                                "ot": {"label": "Match", "rows": []}}})
    data = bundle.read(folder)
    data["folder"] = folder
    p = ivv_view.payload(td, "operator", "bundle", data, None, 0.0, [], run="r2")
    assert p["verdicts"] == recorded["operator"]
    assert p["message"] == "Result of the earlier run r1."
    assert p["unit"]["pass"] == {"max_el": 64.0, "length_s": 578} and p["mismatch"]["dt"]["label"] == "Match"
    assert p["classes"]["auto"] == [{"t": 1}] and p["tm"] == {"received": 3}
    assert p["chains"][0]["hidden"] == ["sat_rx", "proc"] and p["chains"][0]["sat_rx"] is None
    assert p["baseline_usable"] == [judge.baseline_usable(c, "operator") for c in data["record"]["chains"]]
    assert p["evidence"] is None and p["active"] is False
    # same run: no notice; analyst: evidence bundle; a view without records: empty verdict
    assert ivv_view.payload(td, "operator", "bundle", data, None, 0.0, [], run="r1")["message"] is None
    pa = ivv_view.payload(td, "analyst", "bundle", data, None, 0.0, [], run="r1")
    assert pa["evidence"]["pcaps"] == [{"file": "a.pcap"}] and "record.json" in pa["evidence"]["files"]
    assert pa["verdicts"] == {"commands": [], "state": None}


def test_payload_live_computes_verdicts_with_judge_all(tmp_path):
    base_td = testdef.load(REPO / "ivv/tests/T-0116.yaml")
    td = testdef.load(REPO / "ivv/tests/T-0117.yaml")
    folder = bundle.write(tmp_path / "r0", base_td, "", {"chains": _chains(base_td, 1120.0),
                          "tm": {"received": 0}}, {}, {"finished_unix": 1.0, "pass": {"max_el": 64.0, "length_s": 578}})
    base = bundle.read(folder)
    rec = {"chains": _chains(td, 1120.0), "tm": None, "classes": {"auto": [], "unplanned": []}}
    marker = {"test": "T-0117", "run": "r1", "pass": {"max_el": 64.2, "length_s": 579}}
    data = {"active": marker, "record": rec}
    p = ivv_view.payload(td, "operator", "live", data, base, 2000.0, [])
    want = judge.judge_all(rec, base["record"], "operator", 2000.0, td, True)
    assert p["verdicts"] == want and p["active"] is True and p["message"] is None
    assert p["baseline"] == {"id": "T-0116", "run": "r0"}
    assert p["unit"]["pass"] == marker["pass"]
    assert p["baseline_usable"] is None
    far = {**data, "active": {**marker, "pass": {"max_el": 50.0, "length_s": 400}}}
    p2 = ivv_view.payload(td, "operator", "live", far, base, 2000.0, [])
    assert p2["verdicts"]["commands"][0]["label"] == judge.HOLD


def test_payload_baseline_auto_and_live_pass_keys(tmp_path):
    base_td = testdef.load(REPO / "ivv/tests/T-0116.yaml")
    td = testdef.load(REPO / "ivv/tests/T-0117.yaml")
    folder = bundle.write(tmp_path / "r0", base_td, "", {"chains": _chains(base_td, 1120.0), "tm": None,
                          "classes": {"auto": [{"t": 1.0}, {"t": 2.0}], "unplanned": []}}, {}, {"finished_unix": 1.0})
    rec = {"chains": _chains(td, 1120.0), "tm": None, "classes": {"auto": [], "unplanned": []}}
    marker = {"test": "T-0117", "run": "r1", "aos_sim": 1000.0, "los_sim": 1578.0, "tm_on_sim": 1030.0,
              "max_el": 64.2, "length_s": 578}
    p = ivv_view.payload(td, "operator", "live", {"active": marker, "record": rec}, bundle.read(folder), 2000.0, [])
    assert p["baseline_auto"] == 2
    assert p["unit"]["pass"] == {k: marker[k] for k in ("aos_sim", "los_sim", "tm_on_sim", "max_el", "length_s")}
    assert ivv_view.payload(td, "operator", "none", None, None, 0.0, [])["baseline_auto"] is None
    old = bundle.write(tmp_path / "r2", base_td, "", {"chains": [], "tm": None}, {}, {"finished_unix": 1.0})
    assert ivv_view.payload(td, "operator", "live", {"active": marker, "record": rec}, bundle.read(old), 2000.0, [])["baseline_auto"] is None


def _sentinel_record(td):
    ch = chain.Chain(1, "CFS_RADIO CF_NOOP", 1000.0, 1010.0, True, sent=1000.3, rf=1000.5,
                     sat_rx=777.123, proc=777.456, proc_withheld=True,
                     report=chain.Report("ok", 1001.4, "x"))
    cmd = {"t": 1.0, "name": "CF X", "via": "operator",
           "hops": {"O7@jn_sup": 1.0, "C1@jn_ctl": 1.1, "S3@space": 1.2, "S3@sat": 777.789}}
    return {"chains": [ch], "tm": None, "classes": {"auto": [dict(cmd, hops=dict(cmd["hops"]))],
                                                    "unplanned": [dict(cmd, hops=dict(cmd["hops"]))]}}


def test_operator_payload_never_carries_simulator_values(tmp_path):
    import json
    td = testdef.load(REPO / "ivv/tests/T-0116.yaml")
    rec = _sentinel_record(td)
    folder = bundle.write(tmp_path / "r1", td, "", rec, {}, {"finished_unix": 1.0})
    bdata = bundle.read(folder)
    bdata["folder"] = folder
    ldata = {"active": {"test": "T-0116", "run": "r1"}, "record": _sentinel_record(td)}
    sentinels = ("777.123", "777.456", "777.789")
    for source, data in (("bundle", bdata), ("live", ldata)):
        op = ivv_view.payload(td, "operator", source, data, None, 2000.0, [], run="r1")
        text = json.dumps(op, ensure_ascii=False)
        assert not any(s in text for s in sentinels), source
        assert all(c["proc_withheld"] is False for c in op["chains"])
        for k in ("auto", "unplanned"):                      # the ground section remains
            assert op["classes"][k][0]["hops"]["S3@space"] == 1.2
            assert op["classes"][k][0]["hops"]["S3@sat"] is None
        an = json.dumps(ivv_view.payload(td, "analyst", source, data, None, 2000.0, [], run="r1"), ensure_ascii=False)
        assert all(s in an for s in sentinels), source
        assert ldata["record"]["classes"]["auto"][0]["hops"]["S3@sat"] == 777.789   # original unchanged
        dev = ivv_view.payload(td, "developer", source, data, None, 2000.0, [], run="r1")
        assert dev["classes"] == {"auto": [], "unplanned": []}


def _hk(t, n, v=4):
    return {"t": t, "packet": "CF CF_HKPACKET", "seq": n % 16384, "values": {"CMDCOUNTER": v, "ERRCOUNTER": 0}}


class _Link:   # only what live_record uses in LinkMonitor
    tm_log = []

    def __init__(self, cmds):
        self.cmds = cmds

    def command_chains(self):
        return self.cmds


_PASS = {"aos_sim": 1000.0, "los_sim": 1578.0, "tm_on_sim": 1030.0, "max_el": 64.2, "length_s": 578.0}


def test_live_state_check_waits_mid_pass_and_judges_after_los():
    # F-C1: the same report flow as the baseline, but judging the state from a window not yet filled in the middle of the pass gives a false 'impact confirmed'
    td = testdef.load(REPO / "ivv/tests/T-0117.yaml")
    cmds = [{"t": 1120.3, "name": "CFS_RADIO CF_NOOP", "mid": 1, "fc": 0, "via": "operator",
             "hops": {"S3@space": 1120.5, "S3@sat": 1120.6}}]
    stream = [_hk(990.0 + i, i, 4 if 990.0 + i < 1121.0 else 5) for i in range(620)]   # every second, nothing missing
    base_chains, base_classes = chain.build_chains(td, 1000.0, 1578.0, cmds, stream, [], ivv_view.HOP_KEYS)
    base = {"manifest": {"run": "r0", "pass": {"max_el": 64.0, "length_s": 578.0}},
            "record": {"chains": base_chains, "classes": base_classes,
                       "tm": chain.tm_stats(stream, "CF CF_HKPACKET", 1.0, 1030.0, 1578.0, base_classes["auto"])}}
    marker = {"test": "T-0117", "run": "r1", **_PASS}

    def at(now):
        seen = [r for r in stream if r["t"] <= now]
        rec = ivv_view.live_record(td, _Link(cmds), lambda log, pk: seen, 1000.0, 1578.0, 1030.0, now=now)
        return ivv_view.payload(td, "operator", "live", {"active": marker, "record": rec}, base, now, [])

    mid = at(1300.0)
    assert mid["verdicts"]["state"]["label"] == judge.WAIT
    labels = [v["label"] for v in mid["verdicts"]["commands"]] + [mid["verdicts"]["state"]["label"]]
    assert judge.IMPACT not in labels
    assert mid["tm"]["upto"] == 1300.0 and mid["tm"]["expected"] == 270 and mid["tm"]["missing_total"] == 0
    after = at(1590.0)
    assert after["verdicts"]["state"]["label"] == judge.SAME
    assert after["tm"]["upto"] == 1578.0


def test_live_analyst_with_unread_events_never_reads_a_missing_processing_record():
    # F-C2: on-board processing records are not read during the pass. Not reading them must not be read as 'no processing record'
    import dataclasses
    td = testdef.load(REPO / "ivv/tests/T-0117.yaml")
    sched = list(td.schedule)
    sched[0] = dataclasses.replace(sched[0], event="NOOP command")
    td = dataclasses.replace(td, schedule=tuple(sched))
    cmds = [{"t": 1120.3, "name": "CFS_RADIO CF_NOOP", "mid": 1, "fc": 0, "via": "operator",
             "hops": {"S3@space": 1120.5, "S3@sat": 1120.6}}]
    base_ch = chain.Chain(1, "CFS_RADIO CF_NOOP", 1120.0, 1130.3, True, sent=1120.3, rf=1120.5, sat_rx=1120.6,
                          proc=1120.7, report=chain.Report("ok", 1121.4, "CMDCOUNTER +1"))
    base = {"manifest": {"run": "r0", "pass": {"max_el": 64.0, "length_s": 578.0}},
            "record": {"chains": [base_ch], "tm": None, "classes": {"auto": [], "unplanned": []}}}
    rec = ivv_view.live_record(td, _Link(cmds), lambda log, pk: [], 1000.0, 1578.0, 1030.0, now=1200.0)
    c = rec["chains"][0]
    assert (c.proc, c.proc_withheld, c.proc_cause) == (None, True, "unread")
    p = ivv_view.payload(td, "analyst", "live", {"active": {"test": "T-0117", "run": "r1", **_PASS}, "record": rec},
                         base, 1200.0, [])
    v = p["verdicts"]["commands"][0]
    assert v["text"] != "The satellite received it, but there is no processing record" and (v["label"], v["rule"]) == (judge.HOLD, 7)
    assert p["chains"][0]["proc_cause"] == "unread"
    op = ivv_view.payload(td, "operator", "live", {"active": {"test": "T-0117", "run": "r1", **_PASS}, "record": rec},
                          base, 1200.0, [])
    assert op["chains"][0]["proc_cause"] is None and op["chains"][0]["proc_withheld"] is False   # the operator does not see ④


def _ot(seen, read_unix):
    return {"label": "Not checked", "rows": [{"item": "pointing_bias_deg", "name": "Pointing azimuth error", "ref": None,
                                          "seen": seen, "tol": 0.1, "unit": "°", "ref_text": None, "seen_text": None,
                                          "read_at": read_unix, "source": "Flight dynamics (jn-fds) setting"}],
            "note": "No approved mission profile in the DB"}


def test_live_ot_box_is_the_later_of_the_runner_reading_and_the_seat_reading():
    # F-I1: the verdict uses the last read
    td = testdef.load(REPO / "ivv/tests/T-0117.yaml")
    rec = {"chains": [], "tm": None, "classes": {"auto": [], "unplanned": []}}
    marker = {"test": "T-0117", "run": "r1", **_PASS, "mismatch": {"dt": {"label": "Not checked", "rows": []},
                                                                  "ot": _ot(0.0, 100.0)}}
    def ot(settings):
        p = ivv_view.payload(td, "operator", "live", {"active": marker, "record": rec}, None, 0.0, [], settings=settings)
        return p["mismatch"]["ot"]
    assert ot({"read_unix": 200.0, "pointing_bias_deg": 3.0})["rows"][0]["seen"] == 3.0      # [Read settings] comes later
    assert ot({"read_unix": 50.0, "pointing_bias_deg": 3.0})["rows"][0]["seen"] == 0.0       # the runner read comes later
    assert ot(None)["rows"][0]["seen"] == 0.0
    assert marker["mismatch"]["ot"]["rows"][0]["seen"] == 0.0                               # progress marker unchanged
    unread = {**marker, "mismatch": {"dt": {"label": "Not checked", "rows": []},
                                     "ot": {"label": "Not checked", "rows": [], "note": "Not read yet"}}}
    p = ivv_view.payload(td, "operator", "live", {"active": unread, "record": rec}, None, 0.0, [],
                         settings={"read_unix": 50.0, "pointing_bias_deg": 3.0})
    assert p["mismatch"]["ot"]["rows"][0]["seen"] == 3.0                                    # before the runner has read


def test_bundle_ot_box_is_what_the_verdict_used_and_none_reads_settings_without_profile(tmp_path):
    td = testdef.load(REPO / "ivv/tests/T-0116.yaml")
    folder = bundle.write(tmp_path / "r1", td, "", {"chains": [], "tm": None}, {},
                          {"finished_unix": 1.0, "mismatch": {"dt": {"label": "Not checked", "rows": []}, "ot": _ot(0.0, 100.0)}})
    data = bundle.read(folder)
    data["folder"] = folder
    p = ivv_view.payload(td, "operator", "bundle", data, None, 0.0, [], run="r1",
                         settings={"read_unix": 200.0, "pointing_bias_deg": 3.0})
    assert p["mismatch"]["ot"]["rows"][0]["seen"] == 0.0
    p = ivv_view.payload(td, "operator", "none", None, None, 0.0, [],
                         settings={"read_unix": 200.0, "pointing_bias_deg": 3.0}, profile=None)
    ot = p["mismatch"]["ot"]
    assert ot["label"] == "Not checked" and ot["note"] == "No approved mission profile in the DB"
    assert (ot["rows"][0]["ref"], ot["rows"][0]["seen"], ot["rows"][0]["read_at"]) == (None, 3.0, 200.0)


def test_payload_carries_the_last_run_and_bundle_notes(tmp_path):
    td = testdef.load(REPO / "ivv/tests/T-0116.yaml")
    last = {"test": "T-0116", "finished_unix": 5.0, "outcome": "refused", "message": "Not started: x"}
    assert ivv_view.payload(td, "operator", "none", None, None, 0.0, [], last=last)["last"] == last
    assert ivv_view.payload(td, "operator", "none", None, None, 0.0, [])["last"] is None
    note = "Could not read the on-board processing record: judged by round-trip time instead of processing delay"
    folder = bundle.write(tmp_path / "r1", td, "", {"chains": [], "tm": None}, {},
                          {"finished_unix": 1.0, "notes": [note]})
    data = bundle.read(folder)
    data["folder"] = folder
    assert ivv_view.payload(td, "analyst", "bundle", data, None, 0.0, [], run="r1")["evidence"]["notes"] == [note]
    bare = bundle.write(tmp_path / "r2", td, "", {"chains": [], "tm": None}, {}, {"finished_unix": 1.0})
    data = bundle.read(bare)
    data["folder"] = bare
    assert ivv_view.payload(td, "analyst", "bundle", data, None, 0.0, [], run="r2")["evidence"]["notes"] == []


def test_non_finite_reading_reads_as_unconfirmed():
    td = testdef.load(REPO / "ivv/tests/T-0117.yaml")
    for bad in ("3", float("nan"), float("inf"), True):
        p = ivv_view.payload(td, "operator", "none", None, None, 0.0, [],
                             settings={"read_unix": 5.0, "pointing_bias_deg": bad},
                             profile={"pointing_bias_deg": 0.0, "tm_enable_el_deg": 8.0})
        assert p["mismatch"]["ot"]["rows"][0]["seen"] is None and p["mismatch"]["ot"]["label"] == "Not checked"


# ---------------------------------------------------------------- mission performance (attitude error · file reception)
sys.path.insert(0, str(REPO / "tests" / "ivv"))
from cfdp_packets import pdu_packet, tm_row  # noqa: E402


def _attitude(peak, over=0.0):
    """Records of the attitude task. Each value uses a different number so that leaks into the operator response can be found."""
    return {"w0": 1255.0, "w1": 1578.0, "limit_deg": 5.0, "tail_s": 60.0, "n": 300, "complete": True,
            "max": peak, "max_at": 1300.5, "tail_mean": peak - 0.0625, "over_s": over, "first": 1255.0, "last": 1578.0,
            "series": [[1000.0, 161.8125], [1255.0, peak - 0.125], [1578.0, peak - 0.25]],
            "target_q": [0.0, 0.0, 0.0, 1.0], "joined": 0, "unsent": []}


def _file(pct, size=1048576):
    return {"size": size, "received": round(size * pct / 100), "pct": pct, "segments": 3, "gaps": 0 if pct == 100 else 1,
            "w1": 1578.0, "min_pct": 100.0, "sent": 1180.3, "pdus": 5, "tsn": 8, "meta_size": size, "eof_size": size,
            "first": 1180.9, "last": 1290.0, "series": [[1181.0, pct / 2], [1290.0, pct]]}


def _mission_bundle(root, run, td, mission_rec, base=None):
    record = {"chains": [], "tm": None, "classes": {"auto": [], "unplanned": []},
              "mission": {"aos": 1000.0, "los": 1578.0, **mission_rec}}
    verdicts = {v: judge.judge_all(record, base["record"] if base else None, v, float("inf"), td, True) for v in judge.VIEWS}
    folder = bundle.write(root / run, td, "", record, verdicts, {"finished_unix": 1.0, "pass": {"max_el": 64.2, "length_s": 578.0}})
    data = bundle.read(folder)
    data["folder"] = folder
    return data


def test_filter_mission_by_view():
    rec = {"aos": 1000.0, "los": 1578.0, "attitude": _attitude(31.4375, 170.0), "file": _file(16.25)}
    assert ivv_view.filter_mission(rec, "developer") is None and ivv_view.filter_mission(None, "analyst") is None
    assert ivv_view.filter_mission(rec, "analyst") == rec
    op = ivv_view.filter_mission(rec, "operator")
    assert op["attitude"] == {"w0": 1255.0, "w1": 1578.0, "limit_deg": 5.0, "hidden": True}
    assert op["file"] == rec["file"] and (op["aos"], op["los"]) == (1000.0, 1578.0)
    assert "max" in rec["attitude"], "the original is not touched"
    unread = ivv_view.filter_mission({"aos": 1.0, "los": 2.0, "attitude": None, "file": _file(100.0)}, "operator")
    assert unread["attitude"] is None, "a record not read stays absent"


def test_tests_without_mission_tasks_have_no_mission_block(tmp_path):
    td = testdef.load(REPO / "ivv/tests/T-0117.yaml")
    p = ivv_view.payload(td, "analyst", "none", None, None, 0.0, [])
    assert (p["mission"], p["mission_base"], p["mission_req"]) == (None, None, [])
    mission_td = testdef.load(REPO / "ivv/tests/T-0120.yaml")
    none = ivv_view.payload(mission_td, "analyst", "none", None, None, 0.0, [])
    assert (none["mission"], none["mission_req"]) == (None, []), "without a judged test there is no mission performance table"


def test_mission_payload_from_bundles_by_view(tmp_path):
    import json
    base_td, td = testdef.load(REPO / "ivv/tests/T-0120.yaml"), testdef.load(REPO / "ivv/tests/T-0121.yaml")
    base = _mission_bundle(tmp_path, "r0", base_td, {"attitude": _attitude(1.1875), "file": _file(100.0)})
    data = _mission_bundle(tmp_path, "r1", td, {"attitude": _attitude(31.4375, 170.0), "file": _file(16.25)}, base)

    an = ivv_view.payload(td, "analyst", "bundle", data, base, 0.0, [], run="r1")
    assert [(v["task"], v["label"]) for v in an["verdicts"]["mission"]] == [("Attitude control", judge.IMPACT), ("Data delivery", judge.IMPACT)]
    assert an["mission"]["attitude"]["max"] == 31.4375 and an["mission_base"]["attitude"]["max"] == 1.1875
    assert [(r["key"], r["cmp"]["state"], r["base"]["state"]) for r in an["mission_req"]] == [
        ("attitude", "unmet", "met"), ("file", "unmet", "met")]
    assert an["mission_req"][0]["cmp"]["values"] == {"max": 31.4375, "tail_mean": 31.375, "tail_s": 60.0, "over_s": 170.0}
    assert sorted(an["evidence"]["files"]) == ["manifest.json", "record.json", "testdef.yaml", "verdicts.json"]

    op = ivv_view.payload(td, "operator", "bundle", data, base, 0.0, [], run="r1")
    text = json.dumps(op, ensure_ascii=False)
    for simulator_value in ("31.4375", "31.375", "31.3125", "31.1875", "1.1875", "1.125", "1.0625", "0.9375", "161.8125", "1300.5", "170.0"):
        assert simulator_value not in text, f"the operator response contains the simulator record {simulator_value}"
    assert op["mission"]["attitude"] == {"w0": 1255.0, "w1": 1578.0, "limit_deg": 5.0, "hidden": True}
    assert op["mission_base"]["attitude"]["hidden"] is True
    assert op["mission_req"][0]["cmp"] == op["mission_req"][0]["base"] == {"state": "hidden", "note": None, "values": None}
    assert op["mission_req"][1]["cmp"]["values"]["pct"] == 16.25 and op["mission"]["file"]["pct"] == 16.25
    assert [(v["label"], v["metric"]) for v in op["verdicts"]["mission"]][0] == (judge.HOLD, None)
    assert op["verdicts"]["mission"][1]["label"] == judge.IMPACT

    dev = ivv_view.payload(td, "developer", "bundle", data, base, 0.0, [], run="r1")
    assert (dev["mission"], dev["mission_base"], dev["mission_req"], dev["verdicts"]["mission"]) == (None, None, [], [])

    alone = ivv_view.payload(td, "analyst", "bundle", data, None, 0.0, [], run="r1")       # the baseline bundle was not found
    assert alone["mission_base"] is None and alone["mission_req"][0]["base"] == {"state": "hold", "note": "No baseline test", "values": None}
    own = ivv_view.payload(base_td, "analyst", "bundle", base, None, 0.0, [], run="r0")    # the baseline test itself
    assert [r["base"] for r in own["mission_req"]] == [None, None]
    assert [v["label"] for v in own["verdicts"]["mission"]] == ["Requirement met", "Requirement met"]


def test_live_mission_counts_file_data_received_so_far_and_leaves_attitude_for_after_the_pass():
    td = testdef.load(REPO / "ivv/tests/T-0120.yaml")
    marker = {"test": "T-0120", "run": "r1", **_PASS}
    link = _Link([])
    early = ivv_view.live_record(td, link, lambda log, pk: [], 1000.0, 1578.0, 1030.0, now=1100.0)
    assert early["mission"] == {"aos": 1000.0, "los": 1578.0, "attitude": {"pending": True, "limit_deg": 5.0},
                                "file": {"pending": True, "min_pct": 100.0, "size": 1048576}}

    link = _Link([{"t": 1180.3, "name": "CF CF_TX_FILE", "mid": 0x18B3, "fc": 2, "via": "operator", "hops": {}}])
    link.tm_log = [tm_row(1, 1170.0, pdu_packet("data", tsn=7, offset=0)),          # transfers before the transfer command are not counted
                   tm_row(2, 1181.0, pdu_packet("data", tsn=8, offset=0)),
                   tm_row(3, 1181.1, pdu_packet("data", tsn=8, offset=200))]
    rec = ivv_view.live_record(td, link, lambda log, pk: [], 1000.0, 1578.0, 1030.0, now=1200.0)
    f = rec["mission"]["file"]
    assert (f["sent"], f["tsn"], f["received"], f["size"], f["w1"]) == (1180.3, 8, 400, 1048576, 1578.0)
    assert rec["mission"]["attitude"] == {"pending": True, "limit_deg": 5.0}

    mid = ivv_view.payload(td, "analyst", "live", {"active": marker, "record": rec}, None, 1200.0, [])
    assert [v["label"] for v in mid["verdicts"]["mission"]] == [judge.WAIT, judge.WAIT]
    assert mid["mission_req"][1]["cmp"]["state"] == "wait" and mid["mission_req"][1]["cmp"]["values"]["received"] == 400
    assert mid["mission_req"][0]["cmp"] == {"state": "wait", "note": None, "values": None}
    after = ivv_view.payload(td, "analyst", "live", {"active": marker, "record": rec}, None, 1600.0, [])
    assert [v["label"] for v in after["verdicts"]["mission"]] == [judge.WAIT, "Requirement not met"], "the attitude record is judged after the runner collects it"
    op = ivv_view.payload(td, "operator", "live", {"active": marker, "record": rec}, None, 1200.0, [])
    assert op["mission"]["attitude"] == {"limit_deg": 5.0, "pending": True, "hidden": True}
    assert op["mission"]["file"]["received"] == 400


def test_a_bundle_recorded_under_an_older_definition_says_so_and_keeps_its_own_limits(tmp_path):
    import dataclasses
    td = testdef.load(REPO / "ivv/tests/T-0120.yaml")
    data = _mission_bundle(tmp_path, "r1", td, {"attitude": _attitude(4.1875), "file": _file(100.0)})
    same = ivv_view.payload(td, "analyst", "bundle", data, None, 0.0, [], run="r1")
    assert same["message"] is None and same["mission_req"][0]["need"] == "Within 5.0° in the evaluation window"
    att = dataclasses.replace(td.mission.attitude, limit_deg=3.0)                      # the requirement was changed after recording
    edited = dataclasses.replace(td, mission=dataclasses.replace(td.mission, attitude=att))
    now = ivv_view.payload(edited, "analyst", "bundle", data, None, 0.0, [], run="r1")
    assert now["message"] == "The test definition changed after this evidence bundle was recorded."
    assert now["mission_req"][0]["need"] == "Within 5.0° in the evaluation window", "the requirement cell is the criterion this record was judged by"
    assert now["mission_req"][0]["cmp"]["state"] == "met" and now["mission"]["attitude"]["limit_deg"] == 5.0
    other = ivv_view.payload(edited, "analyst", "bundle", data, None, 0.0, [], run="r2")
    assert other["message"] == "Result of the earlier run r1. The test definition changed after this evidence bundle was recorded."
    del data["manifest"]["schedule_key"]
    unknown = ivv_view.payload(edited, "analyst", "bundle", data, None, 0.0, [], run="r1")
    assert unknown["message"] is None, "a bundle without a key pointing to the definition is not reported as changed"


def test_a_baseline_bundle_recorded_again_after_the_verdict_is_named(tmp_path):
    base_td, td = testdef.load(REPO / "ivv/tests/T-0120.yaml"), testdef.load(REPO / "ivv/tests/T-0121.yaml")
    base = _mission_bundle(tmp_path, "r0", base_td, {"attitude": _attitude(1.1875), "file": _file(100.0)})
    data = _mission_bundle(tmp_path, "r1", td, {"attitude": _attitude(31.4375, 170.0), "file": _file(16.25)}, base)
    say = lambda: ivv_view.payload(td, "analyst", "bundle", data, base, 0.0, [], run="r1")["message"]   # noqa: E731
    assert say() is None, "an old bundle that does not record the baseline bundle used for the verdict is not compared"
    data["manifest"]["baseline_finished_unix"] = base["manifest"]["finished_unix"]
    assert say() is None
    base["manifest"]["finished_unix"] = 9.0                        # the baseline test was run again in the same run folder
    assert say() == ("The evidence bundle of baseline test T-0120 was recorded again after this verdict. "
                     "The baseline test column is not the record used for the verdict.")
    assert ivv_view.payload(td, "analyst", "bundle", data, None, 0.0, [], run="r1")["message"] is None


def test_live_record_reads_an_unsent_command_from_the_capture_and_does_not_judge_the_file_task_from_it():
    # the screen during the pass is also set from the same observation record as the runner: the runner's response is not passed on in the progress marker
    td = testdef.load(REPO / "ivv/tests/T-0120.yaml")
    marker = {"test": "T-0120", "run": "r1", **_PASS}
    sent = _Link([{"t": 1180.3, "name": "CF CF_TX_FILE", "mid": 0x18B3, "fc": 2, "via": "operator", "hops": {}}])
    plain = ivv_view.live_record(td, sent, lambda log, pk: [], 1000.0, 1578.0, 1030.0, now=1600.0)
    assert plain["chains"][4].send_failed is False and plain["mission"]["file"]["sent"] == 1180.3
    judged = ivv_view.payload(td, "analyst", "live", {"active": marker, "record": plain}, None, 1600.0, [])
    assert judged["verdicts"]["mission"][1]["label"] == "Requirement not met", "if COSMOS sent the command, it is judged as a file not received"

    link = _Link([{"t": 1180.3, "name": td.schedule[4].command, "mid": None, "fc": None, "via": "operator", "hops": {}}])
    rec = ivv_view.live_record(td, link, lambda log, pk: [], 1000.0, 1578.0, 1030.0, now=1600.0)
    assert rec["chains"][4].send_failed is True and rec["mission"]["file"]["sent"] is None
    mid = ivv_view.payload(td, "analyst", "live", {"active": marker, "record": rec}, None, 1200.0, [])
    assert mid["verdicts"]["mission"][1]["label"] == judge.WAIT
    for view in ("operator", "analyst"):
        after = ivv_view.payload(td, view, "live", {"active": marker, "record": rec}, None, 1600.0, [])
        row = after["verdicts"]["mission"][1]
        assert (row["label"], row["text"]) == (judge.HOLD, "The file transfer command could not be sent to the satellite"), view
        assert after["chains"][4]["emitted"] is False
        assert after["mission_req"][1]["cmp"] == {"state": "hold", "note": "The file transfer command could not be sent to the satellite", "values": None}


def test_the_link_monitor_and_the_chain_builder_read_the_same_command_name():
    # If the side that pairs operator lines with COSMOS commands (nos3_link) and the side that fits them to schedule slots (ivv.chain) read command names differently,
    # a line paired on one side gets a different name on the other
    import nos3_link
    lines = [p.command for name in ("T-0116", "T-0120") for p in testdef.load(REPO / f"ivv/tests/{name}.yaml").schedule]
    lines += ["CF CF_NOOP", "GENERIC_ADCS GENERIC_ADCS_SET_MODE_CC", "TO TO_ENABLE_OUTPUT", "X Y with A 'b with c'"]
    for line in lines:
        assert chain._tail(line) == nos3_link.command_token(line), line


def test_an_unusable_record_shows_its_reason_in_the_cells_and_is_not_a_usable_baseline(tmp_path):
    td = testdef.load(REPO / "ivv/tests/T-0120.yaml")
    data = _mission_bundle(tmp_path, "r1", td, {"attitude": _attitude(1.1875), "file": _file(100.0)})
    data["record"]["chains"] = [chain.Chain(1, td.schedule[0].command, 0.0, 10.0, False, sent=1.0, rf=1.1, sat_rx=1.2)]
    fine = ivv_view.payload(td, "analyst", "bundle", data, None, 0.0, [], run="r1")
    assert fine["baseline_usable"] == [True] and [r["cmp"]["state"] for r in fine["mission_req"]] == ["met", "met"]
    why = "The NOS3 clock is 40.0 s behind the wall clock"
    data["record"]["invalid"] = why
    got = ivv_view.payload(td, "analyst", "bundle", data, None, 0.0, [], run="r1")
    assert got["baseline_usable"] == [False]
    assert [(r["cmp"]["state"], r["cmp"]["note"]) for r in got["mission_req"]] == [("hold", why), ("hold", why)]
    assert got["mission_req"][0]["cmp"]["values"]["max"] == 1.1875, "the value read is shown as is"
    # on the comparison test screen the baseline test field is withheld for that reason too
    cmp_td = testdef.load(REPO / "ivv/tests/T-0121.yaml")
    cmp = _mission_bundle(tmp_path, "r2", cmp_td, {"attitude": _attitude(1.25), "file": _file(100.0)}, data)
    seen = ivv_view.payload(cmp_td, "analyst", "bundle", cmp, data, 0.0, [], run="r2")
    assert [(r["base"]["state"], r["base"]["note"]) for r in seen["mission_req"]] == [("hold", why), ("hold", why)]
    assert {v["text"] for v in seen["verdicts"]["mission"]} == {f"Baseline test: {why}"}
