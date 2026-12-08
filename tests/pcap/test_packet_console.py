"""Packet console decoder tests: PostgreSQL and HTTP messages are fed in as synthetic bytes."""
import re
import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools" / "pcap"))
import packet_console as pc  # noqa: E402


def plain(s):
    """Text with ANSI colour codes removed."""
    return re.sub(r"\x1b\[[0-9;]*m", "", s or "")


def msg(t: bytes, body: bytes) -> bytes:
    return t + struct.pack("!I", len(body) + 4) + body


def test_pg_startup_and_query():
    params = b"user\0postgres\0database\0postgres\0\0"
    startup = struct.pack("!II", 8 + len(params), 196608) + params
    assert "user=postgres" in plain(pc.decode_pg(startup, to_server=True))
    q = msg(b"Q", b"select 'flow-F0c'\0")
    assert "SQL select 'flow-F0c'" in plain(pc.decode_pg(q, to_server=True))


def test_pg_result_rows():
    rowdesc = msg(b"T", struct.pack("!H", 1) + b"?column?\0" + b"\0" * 18)
    datarow = msg(b"D", struct.pack("!H", 1) + struct.pack("!i", 8) + b"flow-F0c")
    done = msg(b"C", b"SELECT 1\0")
    out = plain(pc.decode_pg(rowdesc + datarow + done + msg(b"Z", b"I"), to_server=False))
    assert "Columns ?column?" in out and "Row flow-F0c" in out and "Complete SELECT 1" in out


def test_pg_error():
    err = msg(b"E", b"SERROR\0Mrelation \"x\" does not exist\0\0")
    assert 'relation "x" does not exist' in plain(pc.decode_pg(err, to_server=False))


def test_http_request_and_response():
    assert plain(pc.decode_http(b"GET /F1 HTTP/1.1\r\nHost: x\r\n\r\n")).startswith("GET /F1 HTTP/1.1")
    out = plain(pc.decode_http(b"HTTP/1.0 200 OK\r\nContent-Length: 5\r\n\r\nhello"))
    assert "200 OK" in out and "hello" in out
