"""Reading and writing evidence bundles, finding the latest reference, progress marker."""
import json
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

import pytest  # noqa: E402

from ivv import bundle, chain, testdef  # noqa: E402


def test_write_then_read_round_trips_chains(tmp_path):
    td = testdef.load(REPO / "ivv/tests/T-0116.yaml")
    rec = {"chains": [chain.Chain(1, "CFS_RADIO CF_NOOP", 1120.0, 1130.3, False, sent=1120.3,
                                  report=chain.Report("ok", 1121.4, "CMDCOUNTER +1"))], "tm": {"received": 3}}
    folder = bundle.write(tmp_path / "20261130-run", td, "id: T-0116\n", rec, {"operator": {}},
                          {"finished_unix": 5.0, "pcaps": [{"file": "jn_fw_ctl.pcap", "t0": 1.0, "t1": 2.0}]})
    assert folder == tmp_path / "20261130-run" / "evidence" / "T-0116"
    got = bundle.read(folder)
    assert got["record"]["chains"][0].report.kind == "ok"
    assert got["manifest"]["schedule_key"] == testdef.schedule_key(td) and got["manifest"]["run"] == "20261130-run"
    assert not list(folder.glob("*.pcap"))                      # pcap is only pointed to
    assert (folder / "testdef.yaml").read_text(encoding="utf-8") == "id: T-0116\n"
    assert not list(folder.glob("*.tmp"))


def test_latest_picks_newest_bundle_with_the_same_schedule(tmp_path):
    td = testdef.load(REPO / "ivv/tests/T-0116.yaml")
    for run, fin in (("a", 1.0), ("b", 3.0)):
        bundle.write(tmp_path / run, td, "", {"chains": [], "tm": None}, {}, {"finished_unix": fin})
    (tmp_path / "c" / "evidence" / "T-0116").mkdir(parents=True)
    (tmp_path / "c" / "evidence" / "T-0116" / "manifest.json").write_text('{"schedule_key": "different", "finished_unix": 9}')
    assert bundle.latest(tmp_path, "T-0116", testdef.schedule_key(td)) == tmp_path / "b" / "evidence" / "T-0116"
    assert bundle.latest(tmp_path, "T-0999", "x") is None


def test_latest_skips_broken_manifests(tmp_path):
    td = testdef.load(REPO / "ivv/tests/T-0116.yaml")
    key = testdef.schedule_key(td)
    bundle.write(tmp_path / "a", td, "", {"chains": [], "tm": None}, {}, {"finished_unix": 1.0})
    for run, text in (("bad", "{not json"), ("nokey", '{"finished_unix": 9}'),
                      ("nofin", json.dumps({"schedule_key": key}))):
        d = tmp_path / run / "evidence" / "T-0116"
        d.mkdir(parents=True)
        (d / "manifest.json").write_text(text)
    (tmp_path / "empty" / "evidence" / "T-0116").mkdir(parents=True)
    assert bundle.latest(tmp_path, "T-0116", key) == tmp_path / "a" / "evidence" / "T-0116"


def test_read_revives_old_chain_without_proc_withheld(tmp_path):
    folder = tmp_path / "e"
    folder.mkdir()
    (folder / "manifest.json").write_text("{}")
    (folder / "verdicts.json").write_text("{}")
    old = {"index": 1, "command": "X", "t_planned": 1.0, "deadline_at": 2.0, "has_event": False,
           "sent": None, "rf": None, "sat_rx": None, "proc": None, "report": {"kind": "ok", "t": 1.5, "text": "t"},
           "future_field": 1}
    (folder / "record.json").write_text(json.dumps({"chains": [old, {**old, "report": None}], "tm": None}))
    chains = bundle.read(folder)["record"]["chains"]
    assert chains[0].proc_withheld is False and chains[0].report == chain.Report("ok", 1.5, "t")
    assert chains[1].report is None


def test_active_marker(tmp_path):
    assert bundle.read_active(tmp_path) is None
    bundle.write_active(tmp_path, {"test": "T-0117", "aos_sim": 10.0})
    assert bundle.read_active(tmp_path)["test"] == "T-0117"
    bundle.clear_active(tmp_path)
    assert bundle.read_active(tmp_path) is None
    bundle.clear_active(tmp_path)                                # fine even if missing


def test_read_active_tolerates_garbage(tmp_path):
    (tmp_path / "ivv").mkdir()
    (tmp_path / "ivv" / "active.json").write_text("{half")
    assert bundle.read_active(tmp_path) is None


def _marker(tmp_path, text):
    (tmp_path / "ivv").mkdir(exist_ok=True)
    (tmp_path / "ivv" / "active.json").write_text(text)


def test_marker_status_none_live_and_stale(tmp_path):
    assert bundle.marker_status(tmp_path) == ("none", None)
    bundle.write_active(tmp_path, {"test": "T-0116", "pid": os.getpid()})
    assert bundle.marker_status(tmp_path)[0] == "live"
    bundle.write_active(tmp_path, {"test": "T-0116", "pid": 2 ** 22 + 12345})
    assert bundle.marker_status(tmp_path) == ("stale", {"test": "T-0116", "pid": 2 ** 22 + 12345})
    bundle.write_active(tmp_path, {"test": "T-0116"})            # no pid
    assert bundle.marker_status(tmp_path)[0] == "stale"
    bundle.write_active(tmp_path, {"test": "T-0116", "pid": True})
    assert bundle.marker_status(tmp_path)[0] == "stale"


def test_marker_status_empty_or_non_object_file_is_stale(tmp_path):
    for text in ("", "[1, 2]", "{half"):
        _marker(tmp_path, text)
        assert bundle.marker_status(tmp_path) == ("stale", {})
    assert bundle.stale_text({}) == bundle.STALE_TEXT.format(test="unknown")
    assert "T-0116" in bundle.stale_text({"test": "T-0116"})


def test_marker_and_last_run_files_keep_mode_0644(tmp_path):
    # M9: same mode as when the runner claims it (_claim). Readable even if the console runs as another user
    bundle.write_active(tmp_path, {"test": "T-0117"})
    assert (tmp_path / "ivv" / "active.json").stat().st_mode & 0o777 == 0o644
    bundle.write_last(tmp_path, {"test": "T-0117", "outcome": "ok"})
    assert (tmp_path / "ivv" / "last.json").stat().st_mode & 0o777 == 0o644
    assert not list((tmp_path / "ivv").glob("*.tmp"))


def test_last_run_round_trip_and_garbage(tmp_path):
    assert bundle.read_last(tmp_path) is None
    info = {"test": "T-0116", "finished_unix": 5.0, "outcome": "refused", "message": "Not started: x"}
    bundle.write_last(tmp_path, info)
    assert bundle.read_last(tmp_path) == info
    (tmp_path / "ivv" / "last.json").write_text("[1]")
    assert bundle.read_last(tmp_path) is None


def test_alive_permission_error_counts_as_alive(monkeypatch):
    def deny(pid, sig):
        raise PermissionError
    monkeypatch.setattr(bundle.os, "kill", deny)
    assert bundle.alive(1) is True


def test_a_zombie_is_not_alive_and_its_marker_is_stale(tmp_path):
    import subprocess
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    try:
        os.waitid(os.P_PID, p.pid, os.WEXITED | os.WNOWAIT)     # wait for it to end but do not reap it: zombie
        os.kill(p.pid, 0)                                       # the signal check also succeeds on a zombie (why the old rule was wrong)
        assert bundle.alive(p.pid) is False
        bundle.write_active(tmp_path, {"test": "T-0117", "run": "x", "pid": p.pid})
        assert bundle.marker_status(tmp_path)[0] == "stale"
    finally:
        p.wait()


def test_the_running_process_itself_stays_alive():
    assert bundle.alive(os.getpid()) is True


@pytest.mark.parametrize("name", ["../x.csv", "sub/x.csv", "manifest.json", "record.json", "", "..", ".hidden"])
def test_write_refuses_extra_files_outside_the_folder_or_over_its_own(tmp_path, name):
    td = testdef.load(REPO / "ivv/tests/T-0116.yaml")
    with pytest.raises(ValueError, match="File name not allowed in an evidence bundle"):
        bundle.write(tmp_path / "run", td, "id: T-0116\n", {"chains": []}, {}, {"finished_unix": 1.0}, {name: "x"})
    assert not (tmp_path / "run" / "evidence" / "T-0116" / "manifest.json").exists(), "It does not remain as a completed bundle"


def test_writing_again_leaves_only_the_files_of_this_write(tmp_path):
    # the test was run again in the same run folder. A raw record file left over that this run did not write would look like evidence for this verdict
    td = testdef.load(REPO / "ivv/tests/T-0116.yaml")
    folder = bundle.write(tmp_path / "run", td, "id: T-0116\n", {"chains": []}, {}, {"finished_unix": 1.0},
                          {"attitude.csv": "a\n", "file_pdus.csv": "b\n"})
    (folder / "record.json.x1.tmp").write_text("half written", encoding="utf-8")
    again = bundle.write(tmp_path / "run", td, "id: T-0116\n", {"chains": []}, {}, {"finished_unix": 2.0},
                         {"attitude.csv": "c\n"})
    assert again == folder
    assert sorted(p.name for p in folder.iterdir()) == ["attitude.csv", "manifest.json", "record.json", "testdef.yaml",
                                                        "verdicts.json"]
    assert (folder / "attitude.csv").read_text(encoding="utf-8") == "c\n"
    assert bundle.read(folder)["manifest"]["finished_unix"] == 2.0


def test_a_record_that_cannot_be_written_leaves_the_earlier_bundle_whole(tmp_path):
    td = testdef.load(REPO / "ivv/tests/T-0116.yaml")
    folder = bundle.write(tmp_path / "run", td, "id: T-0116\n", {"chains": []}, {}, {"finished_unix": 1.0},
                          {"attitude.csv": "a\n"})
    with pytest.raises(TypeError):
        bundle.write(tmp_path / "run", td, "id: T-0116\n", {"chains": [object()]}, {}, {"finished_unix": 2.0})
    assert bundle.read(folder)["manifest"]["finished_unix"] == 1.0 and (folder / "attitude.csv").exists()


def test_a_bundle_that_stopped_while_being_rewritten_is_not_a_finished_bundle(tmp_path, monkeypatch):
    # if the old manifest remains, a bundle mixing new records and old verdicts looks complete
    td = testdef.load(REPO / "ivv/tests/T-0116.yaml")
    folder = bundle.write(tmp_path / "run", td, "id: T-0116\n", {"chains": []}, {}, {"finished_unix": 1.0})
    real = bundle._atomic

    def stop_at_verdicts(path, text, mode=None):
        if path.name == "verdicts.json":
            raise OSError("disk full")
        real(path, text, mode)
    monkeypatch.setattr(bundle, "_atomic", stop_at_verdicts)
    with pytest.raises(OSError):
        bundle.write(tmp_path / "run", td, "id: T-0116\n", {"chains": []}, {}, {"finished_unix": 2.0})
    assert not (folder / "manifest.json").exists()
    assert bundle.latest(tmp_path, "T-0116", testdef.schedule_key(td)) is None


def test_the_cosmos_send_observation_round_trips_and_old_bundles_read_as_sent(tmp_path):
    td = testdef.load(REPO / "ivv/tests/T-0116.yaml")
    c = chain.Chain(1, "CFS_RADIO CF_NOOP", 0.0, 10.0, False, sent=1.0, emitted=False)
    folder = bundle.write(tmp_path / "run", td, "", {"chains": [c]}, {}, {"finished_unix": 1.0})
    raw = json.loads((folder / "record.json").read_text(encoding="utf-8"))
    assert raw["chains"][0]["emitted"] is False, "The bundle records the observed facts"
    assert bundle.read(folder)["record"]["chains"][0].send_failed is True
    del raw["chains"][0]["emitted"]
    (folder / "record.json").write_text(json.dumps(raw), encoding="utf-8")
    assert bundle.read(folder)["record"]["chains"][0].send_failed is False
