#!/usr/bin/env python3
"""AgentWatch case generator — writes watertight STL files, stdlib only.

Everything is built from axis-aligned boxes (add / subtract) on a common grid,
then the boundary between filled and empty grid cells is emitted as triangles.
That gives a clean, manifold mesh without OpenSCAD.

Usage:
    python3 gen_case.py                 # defaults below
    python3 gen_case.py --lid 5.5       # after measuring with the gauge
    python3 gen_case.py --board 62 26 9 # after measuring the board (L H T)

Coordinates (mm), as mounted:
    X  along the lid edge, x=0 closed end (notch side), USB end open at x=max
    Y  depth, +Y towards the user (display side)
    Z  up, z=0 = top edge of the MacBook lid
"""
from __future__ import annotations

import argparse
import itertools
import struct
from pathlib import Path

# ---------------------------------------------------------------- parameters
P = dict(
    lid=5.0,        # MacBook lid thickness at the top edge  -> measure with lid_gauge.stl
    pad=1.0,        # felt / rubber pad thickness per side (self-adhesive)
    board_l=58.0,   # 1.9" ST7789 module length (Super Mini sits behind it)  -> verify
    board_h=29.0,   # module height                                           -> verify
    board_t=11.0,   # display module + Super Mini stacked behind + wires      -> verify
    clr=0.4,        # clearance around the board
    wall=1.6,       # back / top / bottom / end walls
    rim=1.2,        # front rim thickness (in front of the display glass)
    rim_overlap=1.4,  # how far the front rim covers the board's top/bottom edge
    stop=2.0,       # front rim at the closed end (board stop)
    lip_t=1.6,      # front hook lip thickness
    lip_h=10.0,     # lip reaches down: 4 mm bezel + ~6 mm menu bar
    tab_t=2.4,      # back tab thickness
    tab_h=50.0,     # back tab length (lever against tipping)
)


def body_boxes(p: dict) -> tuple[list, list]:
    """Return (add, sub) box lists: each box = (x0, x1, y0, y1, z0, z1)."""
    cav_l = p["board_l"] + p["clr"]
    cav_h = p["board_h"] + p["clr"]
    cav_t = p["board_t"] + p["clr"]
    w = p["wall"]
    L = w + cav_l                       # open at the USB end
    D = w + cav_t + p["rim"]
    H = w + cav_h + w
    y0 = -D / 2                         # body centred on the lid edge
    yc0, yc1 = y0 + w, y0 + w + cav_t   # cavity depth range
    zc0, zc1 = w, w + cav_h             # cavity height range

    add = [(0, L, y0, y0 + D, 0, H)]
    sub = [
        (w, L + 1, yc0, yc1, zc0, zc1),                                   # board cavity
        (w + p["stop"], L + 1, yc1 - 0.01, y0 + D + 1,                    # front window
         zc0 + p["rim_overlap"], zc1 - p["rim_overlap"]),
    ]
    # hook: front lip and back tab hang down from the body underside
    f = p["lid"] / 2 + p["pad"]
    add.append((0, L, f, f + p["lip_t"], -p["lip_h"], 0.01))
    add.append((0, L, -f - p["tab_t"], -f, -p["tab_h"], 0.01))
    return add, sub


def gauge_boxes(widths: list[float]) -> tuple[list, list]:
    """Comb with slots of increasing width; slot 1 = narrowest. Marker nub at the narrow end."""
    tooth, depth, slot_d, h = 3.0, 14.0, 10.0, 6.0
    x, sub = tooth, []
    for wdt in widths:
        sub.append((x, x + wdt, -1, slot_d, -1, h + 1))
        x += wdt + tooth
    add = [(0, x, 0, depth, 0, h), (-3, 0, depth - 4, depth, 0, h)]   # body + marker nub
    return add, sub


# ---------------------------------------------------------------- mesher
def mesh(add: list, sub: list) -> list[tuple]:
    xs = sorted({b[i] for b in add + sub for i in (0, 1)})
    ys = sorted({b[i] for b in add + sub for i in (2, 3)})
    zs = sorted({b[i] for b in add + sub for i in (4, 5)})

    def inside(b, c):
        return b[0] < c[0] < b[1] and b[2] < c[1] < b[3] and b[4] < c[2] < b[5]

    nx, ny, nz = len(xs) - 1, len(ys) - 1, len(zs) - 1
    filled = set()
    for i, j, k in itertools.product(range(nx), range(ny), range(nz)):
        c = ((xs[i] + xs[i + 1]) / 2, (ys[j] + ys[j + 1]) / 2, (zs[k] + zs[k + 1]) / 2)
        if any(inside(b, c) for b in add) and not any(inside(b, c) for b in sub):
            filled.add((i, j, k))

    tris = []
    for (i, j, k) in filled:
        x0, x1, y0, y1, z0, z1 = xs[i], xs[i + 1], ys[j], ys[j + 1], zs[k], zs[k + 1]
        # (neighbour offset, quad corners in CCW order seen from outside, normal)
        faces = [
            ((-1, 0, 0), [(x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0)], (-1, 0, 0)),
            ((1, 0, 0), [(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)], (1, 0, 0)),
            ((0, -1, 0), [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], (0, -1, 0)),
            ((0, 1, 0), [(x0, y1, z0), (x0, y1, z1), (x1, y1, z1), (x1, y1, z0)], (0, 1, 0)),
            ((0, 0, -1), [(x0, y0, z0), (x0, y1, z0), (x1, y1, z0), (x1, y0, z0)], (0, 0, -1)),
            ((0, 0, 1), [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], (0, 0, 1)),
        ]
        for (di, dj, dk), q, n in faces:
            if (i + di, j + dj, k + dk) not in filled:
                tris.append((n, q[0], q[1], q[2]))
                tris.append((n, q[0], q[2], q[3]))
    return tris


def check_watertight(tris: list) -> None:
    edges: dict = {}
    for _, a, b, c in tris:
        for e in ((a, b), (b, c), (c, a)):
            edges[e] = edges.get(e, 0) + 1
    # every directed edge must be matched by exactly one reverse edge (closed + consistently oriented)
    bad = [e for e, n in edges.items() if n != 1 or edges.get((e[1], e[0])) != 1]
    if bad:
        raise SystemExit(f"mesh not watertight: {len(bad)} bad edges, e.g. {bad[0]}")


def write_stl(path: Path, tris: list, rotate=None) -> None:
    rot = rotate or (lambda v: v)
    with open(path, "wb") as f:
        f.write(b"AgentWatch".ljust(80, b" "))
        f.write(struct.pack("<I", len(tris)))
        for n, a, b, c in tris:
            f.write(struct.pack("<12fH", *rot(n), *rot(a), *rot(b), *rot(c), 0))


def bbox(tris: list) -> tuple:
    pts = [p for t in tris for p in t[1:]]
    return tuple(round(max(p[i] for p in pts) - min(p[i] for p in pts), 1) for i in range(3))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lid", type=float, help="lid thickness in mm")
    ap.add_argument("--board", type=float, nargs=3, metavar=("L", "H", "T"), help="board size in mm")
    ap.add_argument("--out", type=Path, default=Path(__file__).parent)
    a = ap.parse_args()
    p = dict(P)
    if a.lid:
        p["lid"] = a.lid
    if a.board:
        p["board_l"], p["board_h"], p["board_t"] = a.board

    # case: printed standing on its closed end (x=0 on the bed) -> no overhangs at all,
    # layers lie in the hook's bending plane (strong lip/tab). Rotate X -> Z for the slicer.
    tris = mesh(*body_boxes(p))
    check_watertight(tris)
    stand = lambda v: (v[1], v[2], v[0])          # (x,y,z) -> (y,z,x): x becomes height
    write_stl(a.out / "agentwatch_case.stl", tris, stand)
    print(f"agentwatch_case.stl  {len(tris)} triangles, bbox as mounted (L×D×H) {bbox(tris)} mm, lid {p['lid']} mm")

    widths = [4.0, 4.5, 5.0, 5.5, 6.0, 6.5, 7.0]
    g = mesh(*gauge_boxes(widths))
    check_watertight(g)
    write_stl(a.out / "lid_gauge.stl", g)
    print(f"lid_gauge.stl         {len(g)} triangles, slots {widths} mm (nub = 4.0 end)")


if __name__ == "__main__":
    main()
