#!/usr/bin/env python3
"""AgentWatch component models for the exploded view — writes STL files, stdlib only.

Not for printing: simple box models of the electronics, the cable plug
and the MacBook lid, placed where they sit in the case. Positions are derived from
the same parameters P as gen_case.py (imported, not copied), so they follow the case.

Usage (run after gen_case.py, so the viewer bundle contains the current case):
    python3 gen_parts.py
    python3 gen_parts.py --lid 5.5 --board 62 28 11   # same flags as gen_case.py

Writes:
    parts/*.stl                      components + case.stl (viewer copy), MOUNTED coordinates
    ../mockup/explosion-data.js      case + parts as base64 (window.STL_EMBED) so
                                     ../mockup/explosion.html also works via file://

Coordinates (mm), as mounted — identical to gen_case.py:
    X  along the lid edge, x=0 closed end (notch side), header/USB end at x=L (end wall to L + wall)
    Y  depth, +Y towards the user (display side)
    Z  up, z=0 = top edge of the MacBook lid
"""
from __future__ import annotations

import argparse
import base64
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("gen_case", HERE / "gen_case.py")
gc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gc)

# ---------------------------------------------------------------- component dimensions (estimates)
C = dict(
    pcb_t=1.6,                       # display module PCB
    glass_t=2.5,                     # glass size comes from P scr_l / scr_h (centred on the PCB)
    pin=0.64, pitch=2.54, pins=8,    # header pins
    pin_from_edge=2.0,               # header row centre from the module's header-side edge
    mini_l=22.5, mini_w=18.0, mini_t=1.6,   # ESP32-S3 Super Mini (length along Z, USB down)
    usb_w=9.0, usb_d=3.2, usb_h=7.5,        # USB-C receptacle on the Mini's back face
    kapton_t=0.3,
    plug_w=12.0, plug_d=6.5, plug_h=16.0,   # cable plug overmold
    tongue_w=8.4, tongue_d=2.6, tongue_h=6.0,
    cable=4.5, cable_len=22.0,
    lid_extra=15.0, lid_drop=75.0,   # lid slab overhang along X, height below the edge
)


def geometry(p: dict) -> dict:
    """Derived case positions — taken from gen_case.frame(), so they cannot drift apart."""
    return gc.frame(p)


def parts(p: dict) -> dict[str, list]:
    """Return {name: [box, ...]}; box = (x0, x1, y0, y1, z0, z1), mounted coordinates."""
    g = geometry(p)
    c = dict(C)
    # display module: closed-end edge at x = wall + clr/2, header edge at L - clr/2
    mx0, mx1 = p["wall"] + p["clr"] / 2, g["L"] - p["clr"] / 2
    mz0 = g["zc0"]                            # PCB rests on the floor
    mz1 = mz0 + p["pcb_h"]
    zmid = (mz0 + mz1) / 2
    gy1 = g["glass"]                          # glass front = cavity front
    gy0 = gy1 - c["glass_t"]
    py0 = gy0 - c["pcb_t"]                    # display PCB back face

    # Super Mini: USB centre fixed by usb_x / usb_depth, receptacle on the Mini's back face
    uy = g["usb_y"]
    ry0, ry1 = uy - c["usb_d"] / 2, uy + c["usb_d"] / 2
    sy0, sy1 = ry1, ry1 + c["mini_t"]
    sx0, sx1 = g["ux"] - c["mini_w"] / 2, g["ux"] + c["mini_w"] / 2
    sz0 = mz0
    rz0, rz1 = sz0, sz0 + c["usb_h"]
    if sy1 > py0 - c["kapton_t"]:
        print("WARNING: Super Mini overlaps the display/kapton — usb_depth too small for this stack")

    px = mx1 - c["pin_from_edge"]
    pins = []
    for i in range(c["pins"]):
        pz = zmid + (i - (c["pins"] - 1) / 2) * c["pitch"]
        pins.append((px - c["pin"] / 2, px + c["pin"] / 2, sy0 - 0.6, gy0 - 0.2,
                     pz - c["pin"] / 2, pz + c["pin"] / 2))

    # plug from below: overmold top just under the receptacle, tongue inside it, cable down
    pt = rz0 - 0.3
    plug = [
        (g["ux"] - c["plug_w"] / 2, g["ux"] + c["plug_w"] / 2, uy - c["plug_d"] / 2, uy + c["plug_d"] / 2,
         pt - c["plug_h"], pt),
        (g["ux"] - c["tongue_w"] / 2, g["ux"] + c["tongue_w"] / 2, uy - c["tongue_d"] / 2, uy + c["tongue_d"] / 2,
         pt, pt + c["tongue_h"]),
        (g["ux"] - c["cable"] / 2, g["ux"] + c["cable"] / 2, uy - c["cable"] / 2, uy + c["cable"] / 2,
         pt - c["plug_h"] - c["cable_len"], pt - c["plug_h"]),
    ]

    f, lid = g["f"], p["lid"]
    return {
        "display_glass": [((mx0 + mx1 - p["scr_l"]) / 2, (mx0 + mx1 + p["scr_l"]) / 2, gy0, gy1,
                           zmid - p["scr_h"] / 2, zmid + p["scr_h"] / 2)],
        "display_pcb": [(mx0, mx1, py0, gy0, mz0, mz1)],
        "display_header": pins,
        "kapton": [(sx0, min(sx1, mx1), py0 - c["kapton_t"], py0, sz0, sz0 + c["mini_l"])],
        "supermini_pcb": [(sx0, sx1, sy0, sy1, sz0, sz0 + c["mini_l"])],
        "supermini_usbc": [(g["ux"] - c["usb_w"] / 2, g["ux"] + c["usb_w"] / 2, ry0, ry1, rz0, rz1)],
        "usbc_plug": plug,
        "lid": [(-c["lid_extra"], g["L"] + c["lid_extra"], -lid / 2, lid / 2, -c["lid_drop"], 0)],
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lid", type=float, help="lid thickness in mm")
    ap.add_argument("--board", type=float, nargs=3, metavar=("L", "H", "T"), help="board size in mm")
    ap.add_argument("--out", type=Path, default=HERE / "parts")
    ap.add_argument("--bundle", type=Path, default=HERE.parent / "mockup" / "explosion-data.js")
    a = ap.parse_args()
    p = dict(gc.P)
    if a.lid:
        p["lid"] = a.lid
    if a.board:
        p["board_l"], p["pcb_h"], p["board_t"] = a.board

    a.out.mkdir(exist_ok=True)
    embed = {}
    for name, boxes in parts(p).items():
        tris = gc.mesh(boxes, [])
        gc.check_watertight(tris)
        path = a.out / f"{name}.stl"
        gc.write_stl(path, tris)
        embed[name] = base64.b64encode(path.read_bytes()).decode()
        print(f"parts/{name + '.stl':22s} {len(tris):5d} triangles, bbox {gc.bbox(tris)} mm")

    # case rebuilt from gen_case (same params, incl. braces) but in MOUNTED orientation;
    # agentwatch_case.stl itself is rotated for printing. parts/case.stl is a viewer copy only.
    tris = gc.mesh(*gc.body_boxes(p))
    gc.check_watertight(tris)
    for brace in gc.gussets(p):   # each brace is its own closed shell
        gc.check_watertight(brace)
        tris += brace
    gc.write_stl(a.out / "case.stl", tris)
    embed["case"] = base64.b64encode((a.out / "case.stl").read_bytes()).decode()
    print(f"parts/{'case.stl':22s} {len(tris):5d} triangles, bbox {gc.bbox(tris)} mm (viewer copy, not for printing)")

    cov = gc.mesh(*gc.cover_boxes(p))
    gc.check_watertight(cov)
    gc.write_stl(a.out / "cover.stl", cov)
    embed["cover"] = base64.b64encode((a.out / "cover.stl").read_bytes()).decode()
    print(f"parts/{'cover.stl':22s} {len(cov):5d} triangles, bbox {gc.bbox(cov)} mm (viewer copy)")

    g = geometry(p)
    meta = {k: round(v, 3) for k, v in g.items() if not isinstance(v, tuple)} | {"lid": p["lid"], "tab_h": p["tab_h"], "lip_h": p["lip_h"]}
    a.bundle.write_text(
        "// generated by agentwatch/case/gen_parts.py — do not edit\n"
        f"window.AW_GEOM = {json.dumps(meta)};\n"
        f"window.STL_EMBED = {json.dumps(embed)};\n")
    print(f"{a.bundle.name}: {len(embed)} STLs embedded ({a.bundle.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
