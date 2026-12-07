"""Acceptance check: compares the hashes stored in the two DBs at the handover point (if even one value is missing, it is not a match)."""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "console"))
import acceptance  # noqa: E402

POINTS = [{"point": "배포 인수", "stage": "release", "flow": "F6b",
           "left": "dev-db.releases.manifest_digest", "right": "ops-db.handoffs.manifest_digest",
           "plain": "운용기관이 수신한 배포 목록의 해시값을 개발기관이 송신한 값과 대조한다"}]


def test_match_when_digests_equal():
    out = acceptance.check(POINTS, read=lambda spec: "abc")
    assert out[0]["match"] is True and out[0]["flow"] == "F6b"
    assert out[0]["left"] == out[0]["right"] == "abc"


def test_mismatch_when_digests_differ():
    vals = {"dev-db.releases.manifest_digest": "abc", "ops-db.handoffs.manifest_digest": "zzz"}
    out = acceptance.check(POINTS, read=vals.get)
    assert out[0]["match"] is False and (out[0]["left"], out[0]["right"]) == ("abc", "zzz")


def test_missing_digest_is_not_a_match():
    assert acceptance.check(POINTS, read=lambda spec: None)[0]["match"] is False
    one = {"dev-db.releases.manifest_digest": "abc"}
    assert acceptance.check(POINTS, read=one.get)[0]["match"] is False


def test_result_keeps_what_the_point_says_and_which_columns_were_read():
    out = acceptance.check(POINTS, read=lambda spec: "abc")[0]
    assert (out["point"], out["stage"], out["plain"]) == ("배포 인수", "release", POINTS[0]["plain"])
    assert (out["left_spec"], out["right_spec"]) == (POINTS[0]["left"], POINTS[0]["right"])


def test_no_points_no_rows():
    assert acceptance.check([], read=lambda spec: "abc") == []
