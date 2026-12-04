"""구조도 생성기 시험: 그림이 SoT와 어긋나지 않는지 본다."""
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
GEN = REPO / "tools" / "gen" / "sot_to_drawio.py"


def generate(tmp_path, *sots):
    out = tmp_path / "net.drawio"
    r = subprocess.run([sys.executable, str(GEN), *map(str, sots), "-o", str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "!" not in r.stdout, r.stdout  # 바닥판 겹침 등 배치 경고가 없어야 한다
    return ET.parse(out).getroot()


def sot(name):
    d = REPO / "sot" / name
    return {p: yaml.safe_load((d / f"{p}.yaml").read_text(encoding="utf-8")) for p in ("topology", "policy")}


def cells(diagram, prefix):
    return {c.get("id") for c in diagram.iter("mxCell") if (c.get("id") or "").startswith(prefix)}


def test_every_node_and_link_is_drawn_once(tmp_path):
    root = generate(tmp_path, REPO / "sot" / "current_02", REPO / "sot" / "ot_target")
    pages = root.findall("diagram")
    assert len(pages) == 2
    for page, name in zip(pages, ("current_02", "ot_target")):
        s = sot(name)
        assert cells(page, "n-") == {f"n-{n['id']}" for n in s["topology"]["nodes"]}
        assert cells(page, "l-") == {f"l-{l['id']}" for l in s["topology"]["links"]}
        for c in page.iter("mxCell"):
            if (c.get("id") or "").startswith("l-"):
                link = next(l for l in s["topology"]["links"] if f"l-{l['id']}" == c.get("id"))
                assert {c.get("source"), c.get("target")} == {f"n-{link['a'].split('.')[0]}", f"n-{link['b'].split('.')[0]}"}


def test_deny_flows_are_on_hidden_layer(tmp_path):
    root = generate(tmp_path, REPO / "sot" / "ot_target")
    page = root.find("diagram")
    layer = next(c for c in page.iter("mxCell") if c.get("id") == "L-deny")
    assert layer.get("visible") == "0"
    deny = {f["id"] for f in sot("ot_target")["policy"]["flows"] if f["expect"] == "deny"}
    assert cells(page, "d-") == {f"d-{i}" for i in deny}


def test_deny_flow_labels_come_from_explain_when_present(tmp_path):
    """차단 흐름의 글자는 화면 문구 원천(explain.yaml의 why)을 쓴다. explain.yaml이 없는 구조는 policy의 desc를 쓴다."""
    root = generate(tmp_path, REPO / "sot" / "current_02", REPO / "sot" / "ot_target")
    pilot, target = root.findall("diagram")
    explain = yaml.safe_load((REPO / "sot" / "ot_target" / "explain.yaml").read_text(encoding="utf-8"))
    label = {c.get("id"): c.get("value") for c in target.iter("mxCell") if (c.get("id") or "").startswith("d-")}
    assert label["d-N15"] == f"N15 ✕ {explain['flows']['N15']['why']}"
    for f in sot("current_02")["policy"]["flows"]:
        if f["expect"] == "deny":
            cell = next(c for c in pilot.iter("mxCell") if c.get("id") == f"d-{f['id']}")
            assert cell.get("value") == f"{f['id']} ✕ {f.get('desc', '')}"


def test_missing_view_position_is_an_error(tmp_path):
    src = REPO / "sot" / "current_02"
    dst = tmp_path / "s"
    dst.mkdir()
    for p in ("topology", "ipam", "policy"):
        (dst / f"{p}.yaml").write_text((src / f"{p}.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    view = yaml.safe_load((src / "view.yaml").read_text(encoding="utf-8"))
    del view["place"]["gn-edge"]
    (dst / "view.yaml").write_text(yaml.safe_dump(view, allow_unicode=True), encoding="utf-8")
    r = subprocess.run([sys.executable, str(GEN), str(dst), "-o", str(tmp_path / "x.drawio")], capture_output=True, text=True)
    assert r.returncode != 0 and "gn-edge" in (r.stdout + r.stderr)
