"""Satellite state: turns the last NOS3 telemetry values into values a general user can read."""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "console"))
import nos3_link  # noqa: E402
import satstatus  # noqa: E402

EPS = {"RAW_BATTERY_VOLTAGE": "25199", "RAW_BATTERY_TEMPERATURE": "9000", "RAW_BUS_3P3V": "3300",
       "RAW_BUS_5P0V": "5000", "RAW_BUS_12V": "12000", "RAW_EPS_TEMPERATURE": "12000", "RAW_SA_VOLTAGE": "31000"}
GPS = {"LAT": "19.5474", "LON": "127.25", "ALT": "550123.0", "VEL_X": "2853", "VEL_Y": "-751.5", "VEL_Z": "7076"}
MGR = {"SPACECRAFT_MODE": "3", "BOOT_COUNTER": "19", "ANOM_REBOOT_COUNTER": "1"}
IMU = {"X_ANGULAR_RATE": "-0.00762045", "Y_ANGULAR_RATE": "-0.0014931", "Z_ANGULAR_RATE": "-0.0103623"}
CSS = {f"RAW_CSS_{i}": v for i, v in enumerate(["974", "0", "0", "227", "4", "0"])}
LATEST = {
    0x091A: {"name": "GENERIC_EPS GENERIC_EPS_HK_TLM", "age": 3.0, "fields": EPS},
    0x0871: {"name": "NOVATEL_OEM615 NOVATEL_OEM615_DATA_TLM", "age": 1.0, "fields": GPS},
    0x08F8: {"name": "MGR MGR_HK_TLM", "age": 5.0, "fields": MGR},
    0x0926: {"name": "GENERIC_IMU GENERIC_IMU_DATA_TLM", "age": 1.0, "fields": IMU},
    0x0911: {"name": "GENERIC_CSS GENERIC_CSS_DATA_TLM", "age": 1.0, "fields": CSS},
    0x0805: {"name": "CFS CFE_TIME_HKPACKET", "age": 2.0, "fields": {"SECONDSMET": "3725"}},
}


def build(latest=LATEST):
    return satstatus.build({mid: dict(r, data=b"") for mid, r in latest.items()}, lambda mid, data: latest[mid]["fields"])


def reading(groups, group, label):
    g = next(x for x in groups if x["key"] == group)
    return next(r for r in g["readings"] if r["label"] == label)


def test_power_uses_cosmos_conversions():
    s = build()
    assert reading(s["groups"], "power", "Battery voltage")["value"] == "25.2 V"
    assert reading(s["groups"], "power", "Battery temperature")["value"] == "30.0 °C"
    assert reading(s["groups"], "power", "Solar array voltage")["value"] == "31.0 V"
    rail = reading(s["groups"], "power", "3.3 V bus")
    assert rail["value"] == "3.30 V" and rail["state"] == "ok"


def test_mode_is_named_in_plain_words():
    m = reading(build()["groups"], "mode", "Operating mode")
    assert m["value"] == "Mission mode" and m["state"] == "ok"
    assert reading(build()["groups"], "mode", "Anomalous reboots")["value"] == "1"


def test_gps_position_and_speed():
    s = build()
    assert s["gps"] == {"lat": 19.55, "lon": 127.25, "alt_km": 550.1, "age": 1.0}
    assert reading(s["groups"], "position", "Speed")["value"] == "7.67 km/s"


def test_attitude_rate_in_degrees_per_second_and_sunlight():
    g = build()["groups"]
    assert reading(g, "attitude", "Angular rate")["value"] == "0.74 °/s"
    assert reading(g, "attitude", "Sun sensor")["value"] == "Sunlight"


def test_clock_is_human_duration():
    assert reading(build()["groups"], "computer", "Mission elapsed time (MET)")["value"] == "1 h 2 min 5 s"


def test_nothing_received_gives_empty_groups_with_hint():
    s = satstatus.build({}, lambda mid, data: {})
    assert s["received"] == 0 and s["gps"] is None
    assert all(not g["readings"] for g in s["groups"])


def test_safe_mode_is_a_warning():
    latest = {**LATEST, 0x08F8: {"name": "MGR MGR_HK_TLM", "age": 5.0, "fields": dict(MGR, SPACECRAFT_MODE="1")}}
    m = reading(build(latest)["groups"], "mode", "Operating mode")
    assert m["value"] == "Safe mode" and m["state"] == "warn"


def test_mode_summary_for_the_headline():
    m = build()["mode"]
    assert (m["name"], m["state"], m["boots"], m["anom"], m["age"]) == ("Mission mode", "ok", 19, 1, 5.0)
    safe = build({**LATEST, 0x08F8: dict(LATEST[0x08F8], fields=dict(MGR, SPACECRAFT_MODE="2"))})["mode"]
    assert (safe["name"], safe["state"]) == ("Safe mode (after reboot)", "warn")
    assert satstatus.build({}, lambda mid, data: {})["mode"] is None


def test_telemetry_output_switch_is_reported_for_the_headline():
    assert build()["tm_enabled"] is None                                   # TO state not received yet
    to = {"name": "TO TO_HKPACKET", "age": 2.0, "fields": {"CMDCOUNTER": "2", "ERRCOUNTER": "0", "ENABLEDROUTES": "0"}}
    assert build({**LATEST, 0x0880: to})["tm_enabled"] is False


def test_rejected_commands_add_every_app():
    # Adds up the rejected command counts of each app. Accepted command counts are not added: the attitude control (ADCS) app also counts
    # commands sent by the on-board scheduler, so they grow with every housekeeping packet and cannot be told apart from ground commands
    latest = {**LATEST,
              0x0884: {"name": "CFS CI_HKPACKET", "age": 2.0, "fields": {"CMDCOUNTER": "0", "ERRCOUNTER": "0"}},
              0x0880: {"name": "TO TO_HKPACKET", "age": 2.0, "fields": {"CMDCOUNTER": "2", "ERRCOUNTER": "0", "ENABLEDROUTES": "1"}},
              0x08F8: dict(LATEST[0x08F8], fields=dict(MGR, CMD_COUNT="1", CMD_ERR_COUNT="1")),
              0x0990: {"name": "GENERIC_ADCS GENERIC_ADCS_HK_TLM", "age": 1.0, "fields": {"CMD_COUNT": "227", "CMD_ERR_COUNT": "0"}}}
    g = build(latest)["groups"]
    bad = reading(g, "comms", "Rejected commands")
    assert bad["value"] == "1" and bad["state"] == "warn"
    assert all(r["label"] != "Accepted commands" for r in next(x for x in g if x["key"] == "comms")["readings"])


# ---------------------------------------------------------------- trend: values received during the pass, in time order

HOPS = {"up": [{"flow": "S3", "site": "sat"}], "down": [{"flow": "S4", "site": "sat"}, {"flow": "C2", "site": "ctl"}]}
EPS_ID, GPS_ID, MGR_ID, TO_ID = 0x091A, 0x0871, 0x08F8, 0x0880
NAMES = {EPS_ID: "GENERIC_EPS GENERIC_EPS_HK_TLM", GPS_ID: "NOVATEL_OEM615 NOVATEL_OEM615_DATA_TLM",
         MGR_ID: "MGR MGR_HK_TLM", TO_ID: "TO TO_HKPACKET"}
TABLE: dict[bytes, dict] = {}


def tm(link, t, mid, fields):
    """One telemetry packet in the COSMOS arrival section (C2). A table key goes in the raw slot and decode returns that field."""
    key = f"{mid}@{t}".encode()
    TABLE[key] = fields
    pkt = {"kind": "TM", "mid": mid, "name": NAMES[mid], "seq": len(TABLE) % 16384, "data": key}
    link.observe("C2", "ctl", {"kind": "tlm", "packets": [pkt]}, t)


def decode(mid, data):
    return TABLE[data]


def trends(link):
    tr = satstatus.Trends()
    tr.update(link, decode)
    return tr


def chart(tr, key):
    return next(c for c in tr.json()["charts"] if c["key"] == key)


def test_trends_power_and_temperature_use_cosmos_conversions():
    link = nos3_link.LinkMonitor(HOPS)
    tm(link, 10.0, EPS_ID, EPS)
    tm(link, 12.0, EPS_ID, dict(EPS, RAW_BATTERY_VOLTAGE="25100", RAW_EPS_TEMPERATURE="12500"))
    tr = trends(link)
    power, temp = chart(tr, "power"), chart(tr, "temp")
    assert (power["unit"], temp["unit"]) == ("V", "°C")
    assert [line["label"] for line in power["lines"]] == ["Battery", "Solar array"]
    assert power["lines"][0]["points"] == [[10.0, 25.199], [12.0, 25.1]]
    assert temp["lines"][1]["points"] == [[10.0, 60.0], [12.0, 65.0]]


def test_trends_split_passes_where_telemetry_stops():
    link = nos3_link.LinkMonitor(HOPS)
    for t in (100.0, 101.0, 102.0, 5000.0, 5001.0):
        tm(link, t, EPS_ID, EPS)
    assert trends(link).json()["segments"] == [{"t0": 100.0, "t1": 102.0}, {"t0": 5000.0, "t1": 5001.0}]


def tc(link, t, name="TO TO_NOOP"):
    """One TC frame received by the satellite communication payload (last uplink section)."""
    pkt = {"kind": "TC", "mid": 0x1880, "fc": 0, "seq": 0, "name": name}
    link.observe("S3", "sat", {"kind": "tc_frame", "packets": [pkt]}, t)


def test_trends_count_commands_reaching_the_satellite_and_rejections():
    # Delivered commands: TC frames seen at the satellite-side observation point. Rejected: how much each app's rejection count grew from its first seen value.
    # If the rejection count drops, the satellite computer is taken to have restarted and counted from 0
    link = nos3_link.LinkMonitor(HOPS)
    tm(link, 1.0, TO_ID, {"CMDCOUNTER": "2", "ERRCOUNTER": "0"})
    tm(link, 2.0, MGR_ID, dict(MGR, CMD_COUNT="1", CMD_ERR_COUNT="3"))       # first seen value 3 is the baseline
    tc(link, 3.0)
    tc(link, 3.5)
    tm(link, 4.0, MGR_ID, dict(MGR, CMD_COUNT="1", CMD_ERR_COUNT="4"))       # one rejection
    tm(link, 5.0, TO_ID, {"CMDCOUNTER": "0", "ERRCOUNTER": "0"})             # restarted
    tm(link, 6.0, TO_ID, {"CMDCOUNTER": "0", "ERRCOUNTER": "1"})             # one rejection
    reached, rejected = (line for line in chart(trends(link), "cmd")["lines"])
    assert (reached["label"], rejected["label"]) == ("Commands received by the satellite", "Rejected commands")
    assert reached["points"] == [[3.0, 1], [3.5, 2]]
    assert rejected["points"] == [[4.0, 1], [6.0, 2]]


def test_trends_read_each_packet_once_and_start_over_for_a_new_run():
    link = nos3_link.LinkMonitor(HOPS)
    tm(link, 10.0, EPS_ID, EPS)
    tr = trends(link)
    tr.update(link, decode)
    assert len(chart(tr, "power")["lines"][0]["points"]) == 1
    tr.update(nos3_link.LinkMonitor(HOPS), decode)              # new run: the aggregator changed
    assert tr.json()["segments"] == [] and chart(tr, "power")["lines"][0]["points"] == []


def test_gps_trail_keeps_one_fix_every_ten_seconds():
    link = nos3_link.LinkMonitor(HOPS)
    for k in range(31):
        tm(link, 100.0 + k, GPS_ID, dict(GPS, LAT=f"{10 + k * 0.06:.2f}"))
    trail = trends(link).json()["gps"]["trail"]
    assert [p[0] for p in trail] == [100.0, 110.0, 120.0, 130.0]
    assert trail[0][1:] == [10.0, 127.25]
