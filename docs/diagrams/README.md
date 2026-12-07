# Network diagrams

| File | Contents |
| --- | --- |
| [network.drawio](network.drawio) | draw.io file. Two pages: ① pilot A·B structure (design 02, 24 nodes) ② OT/ICS target structure v0 (56 nodes, 61 links, 25 real containers) |

**This is a generated file. Do not edit the drawing by hand.** Devices, links, addresses, zones and flows are generated from topology, ipam and policy in `sot/<name>/`. Only the screen layout is in `sot/<name>/view.yaml`. Make changes in the source and generate again. The generator checks that the device and link counts match the source, and warns when zone plates overlap.

```bash
python3 tools/gen/sot_to_drawio.py sot/current_02 sot/ot_target -o docs/diagrams/network.drawio
python3 tools/gen/render_drawio.py docs/diagrams/network.drawio --page 0 -o docs/diagrams/pilot_02.png --scale 2
python3 tools/gen/render_drawio.py docs/diagrams/network.drawio --page 1 -o docs/diagrams/ot_target.png --scale 2
python3 -m pytest -q tests/gen
```

## Legend

- **Icons**: icons from the draw.io Citrix (legacy) library. The default draw.io Network library icons are flat and do not give the same 3D look as the reference image.
- **Zone plate colour** = Purdue level. L5 grey, L4 blue, DMZ orange, L3 green, L2 yellow, L1 red.
- **End-device labels**
  - `● Docker` = real container. Its business TCP traffic goes through the network model.
  - `○ INET simulation` = an end device used only to check the structure until its traffic model is decided.
- **Dashed arrows** = allowed business flows. The arrow points in the direction that opens the connection. The label is the flow ID from the source.
  - Blue = between organisations
  - Teal = between zones inside one organisation
  - Purple = inside OT (extended scope)
- **Grey dashed lines and L0 icons** = context outside the model (satellite body, chamber, antenna).

## Layers

Turn them on and off in draw.io with `View → Layers` (Ctrl+Shift+L).

| Layer | Default |
| --- | --- |
| `Zone plates (Purdue level)` | On |
| `Links` | On |
| `Devices` | On |
| `Allowed business flows` | On |
| `Block check (N flows)` | **Off**. When on, it shows the blocked flows (N1–N19) as red ✕ |
| `Title, legend, context outside the model` | On |

## Opening

Open `network.drawio` in draw.io desktop or app.diagrams.net. `render_drawio.py` generates the preview PNGs with headless Chromium and the official draw.io viewer (viewer.diagrams.net), so rendering again needs an internet connection. The preview PNGs are not included in this bundle.

## Limits

This drawing is the **design structure**, not observed traffic. Once real Docker traffic is captured in pilot A·B, the observed paths can be overlaid on this drawing. Planned paths are then dashed and observed segments solid, following the principle in §8 of design 02.
