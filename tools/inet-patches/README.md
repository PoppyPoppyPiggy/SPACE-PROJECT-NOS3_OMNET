# INET 4.5.4 fix patches

Applied to the isolated INET build (default `~/inet-4.5.4-emu`, can be changed with `LIVE_INET_EMU`). [tools/setup/build-inet-emu.sh](../setup/build-inet-emu.sh) applies them automatically before the build and skips patches that are already applied. The installed copy `~/inet-4.5.4` is not touched.

| Patch | Defect | Effect | Test |
| --- | --- | --- | --- |
| [0001-bpdu-cfg-serializer.patch](0001-bpdu-cfg-serializer.patch) | `Ieee8021dBpduSerializer::serialize` does not write the configuration BPDU body (31 bytes) because of the `break;` right after `case BPDU_CFG:` | With `fcsMode = "computed"` (live runs that exchange frames with the real kernel) the BPDU FCS does not match and the receiving switch drops it. RSTP does not work and the ring becomes a loop. It does not show with the default `declared` | [tests/ring/test_rstp_ring.py](../../tests/ring/test_rstp_ring.py) |

How it was found is in "Why the first rehearsal was 26/31" in [live_ot/README.md](../../live_ot/README.md). Whether later INET versions fixed it was not checked.
