"""Matching the same pass again: pass geometry, replay time, writing the scenario file, NOS3 match."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "console"))
import space  # noqa: E402
from ivv import orbit  # noqa: E402

spec = importlib.util.spec_from_file_location("ot_sim", REPO / "live_ot" / "services" / "ot_sim.py")
ot_sim = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ot_sim)

SC = {"epoch": 1_000_000.0, "site": {"name": "Ground station", "latitude_deg": 34.43, "longitude_deg": 127.53},
      "orbit": {"altitude_km": 550, "inclination_deg": 97.6, "raan_deg": 137, "arg_latitude0_deg": 12},
      "horizon_mask_deg": 5}


def test_pass_geometry_finds_the_pass_and_when_telemetry_turns_on():
    first = space.passes(ot_sim.orbit_azel, SC, 0.0, 3 * 3600, 5)[0]
    g = orbit.pass_geometry(ot_sim.orbit_azel, SC, round(first["aos"]), 8.0)
    assert abs(g["aos_tt"] - first["aos"]) < 1 and g["los_tt"] > g["tm_on_tt"] > g["aos_tt"]
    assert ot_sim.orbit_azel(SC, g["tm_on_tt"])[1] >= 8.0 and g["length_s"] == pytest.approx(g["los_tt"] - g["aos_tt"])
    with pytest.raises(ValueError, match="No pass near orbit time"):
        orbit.pass_geometry(ot_sim.orbit_azel, SC, first["aos"] + 1500, 8.0)


def test_replay_epoch_puts_the_pass_lead_seconds_ahead():
    assert orbit.replay_epoch(82.0, 1_000_000.0, 150.0) == 1_000_068.0
    assert orbit.to_sim(82.0, 1_000_068.0, 999_000.0) == 1150.0


def test_apply_epoch_records_the_jump(tmp_path):
    p = tmp_path / "scenario.json"
    p.write_text(json.dumps(dict(SC, clock0_unix=999_000.0)))
    rec = orbit.apply_epoch(p, 1_000_068.0, 1_000_000.0, "T-0117")
    sc = json.loads(p.read_text())
    assert sc["epoch"] == 1_000_068.0 and sc["jumps"][-1] == rec
    assert rec == {"at_unix": 1_000_000.0, "epoch_before": SC["epoch"], "epoch_after": 1_000_068.0, "by": "ivv", "test": "T-0117"}


def test_apply_epoch_refuses_models_without_clock0(tmp_path):
    p = tmp_path / "scenario.json"
    p.write_text(json.dumps(SC))
    with pytest.raises(RuntimeError, match="does not support changing the orbit time during a run"):
        orbit.apply_epoch(p, 5.0, 1.0, "T-0117")
    assert json.loads(p.read_text()) == SC


def test_nos3_synced():
    assert orbit.nos3_synced({"epoch": 100.004}, 100.0)
    assert not orbit.nos3_synced({"epoch": 99.0}, 100.0) and not orbit.nos3_synced(None, 100.0)


def test_pass_geometry_says_when_the_pass_is_too_low_for_telemetry():
    first = space.passes(ot_sim.orbit_azel, SC, 0.0, 3 * 3600, 5)[0]
    with pytest.raises(ValueError, match=r"has a maximum elevation of .*°, below the elevation 89° at which telemetry is turned on") as e:
        orbit.pass_geometry(ot_sim.orbit_azel, SC, round(first["aos"]), 89.0)
    assert "No pass near" not in str(e.value)


def test_apply_epoch_appends_to_existing_jumps_and_keeps_other_keys(tmp_path):
    p = tmp_path / "scenario.json"
    old = {"at_unix": 5.0, "epoch_before": 1.0, "epoch_after": 2.0}
    base = dict(SC, clock0_unix=999_000.0, jumps=[old])
    p.write_text(json.dumps(base))
    rec = orbit.apply_epoch(p, 1_000_068, 1_000_000.0, "T-0117")
    sc = json.loads(p.read_text())
    assert sc["jumps"] == [old, rec] and isinstance(sc["epoch"], float) and isinstance(rec["epoch_after"], float)
    for k in ("site", "orbit", "horizon_mask_deg", "clock0_unix"):
        assert sc[k] == base[k]
    assert not (tmp_path / "scenario.json.tmp").exists()
