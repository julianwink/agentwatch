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
    X  along the lid edge, x=0 notch-side end, USB end at x=max (cover slides out there)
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
    lid=4.0,        # MacBook lid thickness at the top edge (measured 4.0 mm)
    pad=0.5,        # clearance lid <-> lip / tab per side (no felt): slot = lid + 2 * pad
    board_l=62.0,   # 1.9" ST7789 module PCB length (measured)
    pcb_h=28.0,     # module PCB height (measured); it rests on the cavity floor
    board_h=31.5,   # cavity height basis: a 28.5 print was 2-3 mm too tight (cause unknown) -> keep 31.5
    scr_l=46.0,     # screen (glass) size, centred on the PCB (measured)
    scr_h=25.0,
    scr_overlap=0.5,  # front rim covers the glass edge this much on every side
    board_t=11.0,   # thick end: glass + PCB + Super Mini + pin tips (photo ~8.5 + pins)
    clr=0.4,        # clearance around the board
    wall=1.6,       # back / top / bottom / end walls
    rim=1.2,        # front rim thickness (in front of the display glass)
    lip_t=1.6,      # front hook lip thickness
    lip_h=10.0,     # lip reaches down: 4 mm bezel + ~6 mm menu bar
    tab_t=2.4,      # back tab thickness
    tab_h=30.0,     # back tab length: CoG sits over the lid (12 g electronics), 30 mm is plenty
    # USB-C points DOWN (Super Mini soldered straight onto the display header, USB at the GND end).
    # The body is shifted back so the plug clears the lid's back face and the cable runs down behind it.
    usb_depth=6.4,  # USB-C centre behind the display glass front (side photo)
    usb_x=8.1,      # USB-C centre from the module's header-side edge (side photo)
    plug_w=13.0,    # cable plug overmold width (along the lid edge)
    plug_d=7.0,     # cable plug overmold thickness (depth)
    plug_clr=0.6,   # plug clearance behind the lid (incl. pad)
    gusset_h=14.0,  # tall triangular brace at the closed end: height on the body front
    gusset_t=2.0,   # brace thickness (along the lid edge)
    # display support at the closed end: there is no Super Mini behind the display, only air
    disp_t=5.0,     # thin end: display glass + PCB (measured 5 mm)
    rail_l=36.0,    # support rails from the closed end (Super Mini covers the last ~18 mm)
    rail_h=2.5,     # rail height
    rail_z=0.25,    # 2 rails, centred at 1/4 and 3/4 of the PCB height (less material than 3 at the edges)
    # sliding cover on top (board drops in from above): the cover runs in a groove along X on the
    # inside of the front and back walls and leaves at the USB end. Both ends of the body are closed.
    cov_t=1.4,      # cover plate thickness
    groove_d=0.8,   # groove depth into the front / back wall (cover overlap per side)
    groove_wall=1.2,  # wall left outside the groove; a bead on the outside makes up the difference
    slide_clr=0.2,  # cover <-> groove side clearance (per side)
    slide_gap=0.25,  # cover <-> groove ceiling clearance
    top_lip=1.0,    # lip above the groove (holds the cover down)
    det_i=0.15,     # detent: bump on the end wall top lifts the cover this much more than the gap
    det_w=4.0,      # detent bump width (y)
)


def frame(p: dict) -> dict:
    """Derived case dimensions, mounted coordinates (shared by case, braces, cover, gen_parts)."""
    w, clr = p["wall"], p["clr"]
    cav_l, cav_h, cav_t = p["board_l"] + clr, p["board_h"] + clr, p["board_t"] + clr
    L = w + cav_l                       # cavity end; the USB end wall runs from L to L + w
    D = w + cav_t + p["rim"]
    f = p["lid"] / 2 + p["pad"]         # lid face incl. clearance, front (+f) and back (-f)
    # Place the body so the downward plug's front face clears the lid's back face.
    glass = -f - p["plug_clr"] + p["usb_depth"] - p["plug_d"] / 2   # y of the display glass front
    y1 = glass + p["rim"]               # body front
    zc1 = w + cav_h                     # cavity top = groove floor = cover underside
    zg1 = zc1 + p["cov_t"] + p["slide_gap"]  # groove ceiling
    usb_y = glass - p["usb_depth"]
    ux = L - clr / 2 - p["usb_x"]       # plug centre along the edge
    sx, sz = w + clr / 2 + p["board_l"] / 2, w + p["pcb_h"] / 2   # screen centre (PCB on the floor)
    hl, hh = p["scr_l"] / 2 - p["scr_overlap"], p["scr_h"] / 2 - p["scr_overlap"]
    return dict(L=L, X=L + w, D=D, H=zg1 + p["top_lip"], f=f, glass=glass, y1=y1, y0=y1 - D,
                yc0=y1 - D + w, yc1=y1 - D + w + cav_t, zc0=w, zc1=zc1, zg1=zg1,
                usb_y=usb_y, ux=ux, win=(sx - hl, sx + hl, sz - hh, sz + hh), hx0=ux - p["plug_w"] / 2 - 0.5, hx1=ux + p["plug_w"] / 2 + 0.5,
                bead_f=max(0.0, p["groove_wall"] + p["groove_d"] - p["rim"]),
                bead_b=max(0.0, p["groove_wall"] + p["groove_d"] - w))


def detent(p: dict, g: dict, grow: float = 0.0) -> list:
    """Detent bump on the USB end wall top (2 steps each side), mounted coordinates.
    grow > 0 gives the matching pocket in the cover underside."""
    h = p["slide_gap"] + p["det_i"]
    xm, yc = g["L"] + p["wall"] / 2, (g["yc0"] + g["yc1"]) / 2
    y0, y1 = yc - p["det_w"] / 2 - grow, yc + p["det_w"] / 2 + grow
    z0 = g["zc1"] - 0.01
    return [(xm - 0.7 - grow, xm + 0.7 + grow, y0, y1, z0, g["zc1"] + h / 2 + grow),
            (xm - 0.3 - grow, xm + 0.3 + grow, y0, y1, z0, g["zc1"] + h + grow)]


def body_boxes(p: dict) -> tuple[list, list, list]:
    """Return (add, sub, keep) box lists: each box = (x0, x1, y0, y1, z0, z1).

    The display's header edge (with the USB-C plug below it) sits at the USB end x = L.
    The board drops in from the top; the cover slides in from the USB end."""
    g = frame(p)
    w, L, X, H = p["wall"], g["L"], g["X"], g["H"]
    y0, y1, yc0, yc1, zc0, zc1 = g["y0"], g["y1"], g["yc0"], g["yc1"], g["zc0"], g["zc1"]
    gd, usb_y = p["groove_d"], g["usb_y"]
    zb = zc1 - 1.0                                                      # beads start here

    add = [(0, X, y0, y1, 0, H),
           (0, X, y1 - 0.01, y1 + g["bead_f"], zb, H),                 # front bead (groove)
           (0, X, y0 - g["bead_b"], y0 + 0.01, zb, H)]                 # back bead
    sub = [
        (w, L, yc0, yc1, zc0, zc1 + 0.01),                              # board cavity
        (w, X + 1, yc0, yc1, zc1, H + 1),                               # opening between the lips
        (w, X + 1, yc0 - gd, yc1 + gd, zc1, g["zg1"]),                  # cover groove, open at the USB end
        (g["win"][0], g["win"][1], yc1 - 0.01, y1 + 1,                 # front window, centred on the screen
         g["win"][2], g["win"][3]),
        (g["hx0"], g["hx1"], usb_y - p["plug_d"] / 2 - 0.5, usb_y + p["plug_d"] / 2 + 0.5,  # plug hole
         -1, zc0 + 0.01),
    ]
    # front lip: shelf on the lid edge from the body front to the lip, lip hangs down
    f = g["f"]
    if y1 < f + p["lip_t"]:
        add.append((0, X, y1 - 0.01, f + p["lip_t"], 0, w))
    add.append((0, X, f, f + p["lip_t"], -p["lip_h"], 0.01))
    # back tab: stops short of the plug so the cable runs down beside it
    add.append((0, g["hx0"] - 1.0, -f - p["tab_t"], -f, -p["tab_h"], 0.01))
    # 2 rails behind the display at the closed end: stop it tilting back
    ry1 = yc1 - p["disp_t"] - p["clr"] / 2
    rh, ph = p["rail_h"], p["pcb_h"]
    keep = [(w - 0.01, w + p["rail_l"], yc0 - 0.01, ry1, zr - rh / 2, zr + rh / 2)
            for zr in (zc0 + ph * p["rail_z"], zc0 + ph * (1 - p["rail_z"]))]
    keep += detent(p, g)
    return add, sub, keep


def gussets(p: dict) -> list[list[tuple]]:
    """Braces between body front and front lip (stiffen the hook). Closed prisms that overlap the
    body by 0.5 mm (slicers merge them):
    - full-width wedge from the lip edge up to the bottom of the screen window (hides nothing),
    - a tall triangle at each end; the front is solid behind both (outside the screen window)."""
    g = frame(p)
    w, X, y1 = p["wall"], g["X"], g["y1"]
    win_z0 = g["win"][2]                        # bottom edge of the screen window
    lip = g["f"] + p["lip_t"]
    wedge = [(y1 - 0.5, w - 0.5), (lip, w - 0.5), (y1 - 0.5, win_z0)]
    tall = [(y1 - 0.5, w - 0.5), (lip, w - 0.5), (y1 - 0.5, p["gusset_h"])]
    t = p["gusset_t"]
    return [prism(0, X, wedge), prism(0, t, tall), prism(X - t, X, tall)]


def cover_boxes(p: dict) -> tuple[list, list]:
    """Sliding cover, mounted coordinates (pushed fully in, against the closed end wall).
    Underside: detent pocket over the USB end wall. Top: 3 grip grooves near the USB end."""
    g = frame(p)
    gd, sc, zc1, zt = p["groove_d"], p["slide_clr"], g["zc1"], g["zc1"] + p["cov_t"]
    x0, x1 = p["wall"], g["X"] - 0.2
    add = [(x0, x1, g["yc0"] - gd + sc, g["yc1"] + gd - sc, zc1, zt)]
    sub = detent(p, g, grow=0.15)
    yc = (g["yc0"] + g["yc1"]) / 2
    for k in range(3):
        gx = x1 - 3.0 - 2.0 * k
        sub.append((gx - 0.4, gx + 0.4, yc - 4.0, yc + 4.0, zt - 0.4, zt + 1))
    return add, sub


def prism(x0: float, x1: float, tri: list) -> list[tuple]:
    """Closed triangular prism along X; tri = 3 (y, z) points, counter-clockwise seen from +X."""
    def cross(u, v):
        return (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])

    def face(a, b, c):
        n = cross(tuple(b[i] - a[i] for i in range(3)), tuple(c[i] - a[i] for i in range(3)))
        m = sum(v * v for v in n) ** 0.5 or 1
        return (tuple(v / m for v in n), a, b, c)

    (ya, za), (yb, zb), (yc, zc) = tri
    A0, B0, C0 = (x0, ya, za), (x0, yb, zb), (x0, yc, zc)
    A1, B1, C1 = (x1, ya, za), (x1, yb, zb), (x1, yc, zc)
    tris = [face(A1, B1, C1), face(A0, C0, B0)]
    for P0, Q0, P1, Q1 in ((A0, B0, A1, B1), (B0, C0, B1, C1), (C0, A0, C1, A1)):
        tris += [face(P0, Q0, Q1), face(P0, Q1, P1)]
    return tris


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
def mesh(add: list, sub: list, keep: list = ()) -> list[tuple]:
    """Union of add minus sub, plus keep (solid even inside sub, e.g. ribs in the cavity)."""
    keep = list(keep)
    xs = sorted({b[i] for b in add + sub + keep for i in (0, 1)})
    ys = sorted({b[i] for b in add + sub + keep for i in (2, 3)})
    zs = sorted({b[i] for b in add + sub + keep for i in (4, 5)})

    def inside(b, c):
        return b[0] < c[0] < b[1] and b[2] < c[1] < b[3] and b[4] < c[2] < b[5]

    nx, ny, nz = len(xs) - 1, len(ys) - 1, len(zs) - 1
    filled = set()
    for i, j, k in itertools.product(range(nx), range(ny), range(nz)):
        c = ((xs[i] + xs[i + 1]) / 2, (ys[j] + ys[j + 1]) / 2, (zs[k] + zs[k + 1]) / 2)
        if any(inside(b, c) for b in keep) or (any(inside(b, c) for b in add) and not any(inside(b, c) for b in sub)):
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
        p["board_l"], p["pcb_h"], p["board_t"] = a.board

    # case: printed standing on its closed end (x=0 on the bed) -> no overhangs at all,
    # layers lie in the hook's bending plane (strong lip/tab). Rotate X -> Z for the slicer.
    tris = mesh(*body_boxes(p))
    check_watertight(tris)
    for g in gussets(p):      # each brace is its own closed shell
        check_watertight(g)
        tris += g
    stand = lambda v: (v[1], v[2], v[0])          # (x,y,z) -> (y,z,x): x becomes height
    write_stl(a.out / "agentwatch_case.stl", tris, stand)
    print(f"agentwatch_case.stl  {len(tris)} triangles, bbox as mounted (L×D×H) {bbox(tris)} mm, lid {p['lid']} mm")

    # cover: printed flat, underside on the bed (detent pocket opens to the bed, grip grooves on top)
    cov = mesh(*cover_boxes(p))
    check_watertight(cov)
    write_stl(a.out / "agentwatch_cover.stl", cov)
    print(f"agentwatch_cover.stl  {len(cov)} triangles, bbox {bbox(cov)} mm")

    widths = [4.0, 4.5, 5.0, 5.5, 6.0, 6.5, 7.0]
    g = mesh(*gauge_boxes(widths))
    check_watertight(g)
    write_stl(a.out / "lid_gauge.stl", g)
    print(f"lid_gauge.stl         {len(g)} triangles, slots {widths} mm (nub = 4.0 end)")


if __name__ == "__main__":
    main()
