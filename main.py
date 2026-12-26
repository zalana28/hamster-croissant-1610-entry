#!/usr/bin/env python3
"""Hamster vs. Croissant: The Wordless Rescue.

Pure Python standard library. A small shape rasterizer (gradients,
ellipses, scanline polygons, tapered bezier strokes) paints the scene
into a 2x supersampled buffer, box-downsamples it, and encodes a
1024x1024 PNG with zlib + struct. No text anywhere in the picture.
Fully deterministic: no randomness, no clock.
"""

import math
import os
import struct
import zlib

OUT = 1024
SS = 2
W = OUT * SS


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    def __init__(self):
        self.buf = bytearray(W * W * 3)
        self._tables = {}

    # ---- low level row span (coords already in buffer pixels) ----
    def _span(self, y, x0, x1, color, alpha):
        if y < 0 or y >= W:
            return
        x0 = max(0, x0)
        x1 = min(W, x1)
        if x1 <= x0:
            return
        i0 = (y * W + x0) * 3
        i1 = (y * W + x1) * 3
        if alpha >= 1.0:
            self.buf[i0:i1] = bytes(color) * (x1 - x0)
        else:
            # per-channel lookup tables: same blend math, C-speed apply
            key = (color, alpha)
            tables = self._tables.get(key)
            if tables is None:
                ia = 1.0 - alpha
                tables = [bytes(int(color[ch] * alpha + v * ia)
                                for v in range(256)) for ch in range(3)]
                self._tables[key] = tables
            buf = self.buf
            for ch in range(3):
                buf[i0 + ch:i1:3] = bytes(buf[i0 + ch:i1:3]).translate(
                    tables[ch])

    # ---- shapes (coords in 1024 space) ----
    def rect(self, x0, y0, x1, y1, color, alpha=1.0):
        for y in range(int(y0 * SS), int(y1 * SS)):
            self._span(y, int(x0 * SS), int(x1 * SS), color, alpha)

    def vgrad(self, x0, y0, x1, y1, top, bottom):
        rows = max(1, int((y1 - y0) * SS))
        for k in range(rows):
            y = int(y0 * SS) + k
            self._span(y, int(x0 * SS), int(x1 * SS),
                       mix(top, bottom, k / rows), 1.0)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0):
        CX, CY, RX, RY = cx * SS, cy * SS, rx * SS, ry * SS
        for y in range(int(CY - RY), int(CY + RY) + 1):
            t = (y + 0.5 - CY) / RY
            if abs(t) >= 1.0:
                continue
            half = RX * math.sqrt(1.0 - t * t)
            self._span(y, int(CX - half), int(CX + half) + 1, color, alpha)

    def circle(self, cx, cy, r, color, alpha=1.0):
        self.ellipse(cx, cy, r, r, color, alpha)

    def poly(self, pts, color, alpha=1.0):
        P = [(x * SS, y * SS) for x, y in pts]
        n = len(P)
        ys = [p[1] for p in P]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            yc = y + 0.5
            nodes = []
            for i in range(n):
                x0, y0 = P[i]
                x1, y1 = P[(i + 1) % n]
                if (y0 <= yc < y1) or (y1 <= yc < y0):
                    nodes.append(x0 + (yc - y0) * (x1 - x0) / (y1 - y0))
            nodes.sort()
            for k in range(0, len(nodes) - 1, 2):
                self._span(y, int(nodes[k]), int(nodes[k + 1]) + 1,
                           color, alpha)

    def rellipse(self, cx, cy, rx, ry, deg, color, alpha=1.0):
        """Rotated ellipse as a 44-gon."""
        a = math.radians(deg)
        ca, sa = math.cos(a), math.sin(a)
        pts = []
        for i in range(44):
            t = 2.0 * math.pi * i / 44
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
        self.poly(pts, color, alpha)

    def line(self, x0, y0, x1, y1, width, color, alpha=1.0):
        dist = math.hypot(x1 - x0, y1 - y0)
        steps = max(2, int(dist / max(1.0, width * 0.35)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t,
                        width / 2.0, color, alpha)

    def curve(self, p0, p1, p2, p3, w0, w1, color, alpha=1.0):
        """Cubic bezier stroke, width tapering w0 -> w1."""
        approx = (abs(p3[0]-p0[0]) + abs(p3[1]-p0[1]) + 200)
        steps = max(40, int(approx / max(2.0, min(w0, w1) * 0.4)))
        for i in range(steps + 1):
            t = i / steps
            u = 1.0 - t
            x = (u**3 * p0[0] + 3 * u * u * t * p1[0]
                 + 3 * u * t * t * p2[0] + t**3 * p3[0])
            y = (u**3 * p0[1] + 3 * u * u * t * p1[1]
                 + 3 * u * t * t * p2[1] + t**3 * p3[1])
            self.circle(x, y, (w0 + (w1 - w0) * t) / 2.0, color, alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color, alpha=1.0):
        steps = max(8, int(abs(a1 - a0) * 1.2))
        prev = None
        for i in range(steps + 1):
            t = math.radians(a0 + (a1 - a0) * i / steps)
            p = (cx + rx * math.cos(t), cy + ry * math.sin(t))
            if prev:
                self.line(prev[0], prev[1], p[0], p[1], width, color, alpha)
            prev = p

    def ring(self, cx, cy, rx, ry, width, color, alpha=1.0):
        self.arc(cx, cy, rx, ry, 0, 360, width, color, alpha)


# ---------------------------------------------------------------- palette
CREAM = (252, 238, 214)
WALL_TOP = (250, 226, 188)
WALL_BOT = (244, 205, 158)
TILE = (168, 205, 190)
TILE_LINE = (238, 232, 205)
WOOD = (196, 132, 78)
WOOD_D = (158, 98, 54)
WOOD_L = (222, 164, 104)
INK = (74, 44, 30)
GOLD = (232, 158, 66)
GOLD_L = (248, 196, 104)
GOLD_D = (196, 112, 40)
CRUST = (168, 88, 34)
FUR = (238, 176, 110)
FUR_D = (214, 140, 78)
BELLY = (255, 240, 216)
PINK = (244, 150, 140)
RED = (205, 74, 60)
TEAL = (64, 140, 140)


def kitchen(c):
    c.vgrad(0, 0, 1024, 700, WALL_TOP, WALL_BOT)
    # tiled backsplash band
    c.rect(0, 430, 1024, 700, TILE)
    for x in range(0, 1025, 86):
        c.rect(x, 430, x + 5, 700, TILE_LINE)
    for y in range(430, 701, 68):
        c.rect(0, y, 1024, y + 5, TILE_LINE)
    c.rect(0, 424, 1024, 434, (140, 178, 162))

    # window, upper left, morning light
    c.rect(58, 62, 356, 392, (120, 82, 54))
    c.rect(76, 80, 338, 374, (255, 240, 196))
    c.vgrad(76, 80, 338, 374, (255, 246, 205), (250, 214, 150))
    c.circle(150, 150, 44, (255, 252, 228))          # sun
    c.circle(150, 150, 66, (255, 244, 190), 0.45)
    c.ellipse(262, 322, 72, 40, (186, 205, 150))     # hills
    c.ellipse(148, 344, 68, 34, (158, 190, 132))
    c.rect(198, 80, 214, 374, (120, 82, 54))
    c.rect(76, 216, 338, 232, (120, 82, 54))
    # little plant on the sill
    c.poly([(286, 374), (330, 374), (322, 414), (294, 414)], (196, 96, 66))
    for dx, dy, r in ((-16, -26, 17), (2, -40, 20), (20, -24, 16), (4, -16, 15)):
        c.circle(308 + dx, 374 + dy, r, (92, 158, 96))
    # light shafts across the room
    c.poly([(90, 120), (340, 90), (760, 700), (420, 700)],
           (255, 238, 180), 0.16)
    c.poly([(120, 300), (340, 260), (900, 700), (640, 700)],
           (255, 238, 180), 0.12)

    # shelf with jars, upper right (blank labels: plain bands, no lettering)
    c.rect(560, 268, 978, 286, WOOD_D)
    c.rect(560, 268, 978, 276, WOOD_L)
    jars = [(596, 196, 62, 72, (232, 196, 130)), (678, 178, 54, 90, (214, 150, 96)),
            (750, 204, 66, 64, (240, 214, 160)), (838, 186, 52, 82, (198, 120, 84))]
    for x, y, w, h, col in jars:
        c.rect(x, y, x + w, y + h, col)
        c.rect(x - 4, y - 14, x + w + 4, y, WOOD_D)
        c.rect(x + 8, y + h * 0.38, x + w - 8, y + h * 0.68, CREAM)
    # hanging pan + ladle
    c.line(472, 60, 472, 128, 7, INK)
    c.circle(472, 196, 64, (96, 96, 104))
    c.circle(472, 196, 50, (128, 128, 138))
    c.circle(472, 196, 30, (108, 108, 118))
    c.line(520, 60, 540, 210, 8, WOOD_D)
    c.ellipse(544, 232, 20, 28, (150, 150, 158))

    # pendant lamp, warm glow
    c.line(848, 0, 848, 74, 6, INK)
    c.poly([(788, 150), (908, 150), (872, 74), (824, 74)], (196, 84, 64))
    c.ellipse(848, 152, 60, 13, (250, 214, 140))
    c.circle(848, 176, 120, (255, 226, 160), 0.20)
    c.circle(848, 176, 70, (255, 232, 180), 0.22)


def counter(c):
    # counter top surface + front face
    c.poly([(0, 700), (1024, 700), (1024, 1024), (0, 1024)], WOOD)
    c.vgrad(0, 700, 1024, 1024, WOOD_L, WOOD)
    c.rect(0, 700, 1024, 716, (238, 186, 122))
    c.rect(0, 952, 1024, 1024, WOOD_D)
    c.rect(0, 944, 1024, 954, (128, 76, 42))
    for y, a in ((770, 0.35), (838, 0.28), (906, 0.32)):
        c.curve((-20, y), (300, y - 14), (700, y + 12), (1044, y - 6),
                5, 5, WOOD_D, a)
    # checkered tea towel draped at the left edge
    c.poly([(0, 716), (128, 716), (116, 920), (0, 936)], (250, 244, 228))
    for x in range(8, 124, 30):
        c.line(x, 720, x - 8, 928, 9, RED, 0.75)
    for y in range(752, 916, 34):
        c.line(0, y, 122, y - 6, 9, RED, 0.75)


def croissant(c):
    """Enormous crescent: fat segments along an arc, tips curling down."""
    # plate peeking out under the right half
    c.ellipse(716, 800, 268, 42, (90, 60, 40), 0.25)
    c.ellipse(724, 790, 264, 40, (250, 246, 238))
    c.ellipse(724, 786, 220, 30, (226, 232, 234))
    c.ring(724, 788, 264, 40, 5, (196, 206, 210))

    # segment centres along a crescent arc, (x, y, rx, ry, tilt)
    segs = [
        (440, 748, 54, 38, 35),     # left tip (the one being dragged)
        (502, 698, 80, 62, 26),
        (582, 658, 102, 84, 14),
        (680, 642, 120, 100, 2),    # fat middle
        (786, 654, 108, 90, -12),
        (868, 694, 86, 68, -28),
        (922, 752, 56, 42, -42),    # right tip
    ]
    # soft shadow under the whole pastry
    c.ellipse(690, 806, 310, 40, (90, 55, 30), 0.28)
    for x, y, rx, ry, tilt in segs:
        c.rellipse(x, y + 6, rx + 5, ry + 5, tilt, CRUST)
    shades = [GOLD_D, GOLD, GOLD_L, GOLD, GOLD_L, GOLD, GOLD_D]
    for (x, y, rx, ry, tilt), col in zip(segs, shades):
        c.rellipse(x, y, rx, ry, tilt, col)
    # baked ridges between segments + glossy highlights
    for x, y, rx, ry, tilt in segs:
        c.rellipse(x - rx * 0.30, y - ry * 0.38, rx * 0.42, ry * 0.26,
                   tilt, (255, 226, 158), 0.55)
        c.arc(x, y, rx * 0.84, ry * 0.84, 125, 225, 5, CRUST, 0.35)
    # flaky scored lines on the fat middle
    for dx in (-40, 8):
        c.curve((680 + dx - 22, 566), (680 + dx, 612),
                (680 + dx, 652), (680 + dx - 18, 700), 6, 6, CRUST, 0.25)
    # a few loose flakes on the counter
    for x, y, r in ((470, 812, 13), (560, 846, 10), (872, 838, 12),
                    (952, 792, 9), (640, 868, 8)):
        c.rellipse(x, y, r + 6, r * 0.6, 24, GOLD_L)
        c.rellipse(x, y, r, r * 0.45, 24, GOLD)


def hamster(c):
    """Tiny hero leaning back-left, hauling on a rope tied to the tip."""
    # skid marks + shadow
    c.ellipse(262, 838, 150, 26, (90, 55, 30), 0.30)
    for dy in (0, 22):
        c.curve((150, 826 + dy), (240, 818 + dy), (330, 824 + dy),
                (408, 812 + dy), 7, 3, (120, 76, 44), 0.55)

    # rope from paws to the croissant tip, pulled taut (two strands)
    c.line(360, 706, 448, 736, 10, (150, 108, 64))
    c.line(360, 706, 448, 736, 4, (196, 156, 100))
    c.circle(424, 722, 12, (128, 90, 52))            # knot

    # tail
    c.circle(158, 760, 24, BELLY)
    c.ring(158, 760, 24, 24, 5, FUR_D)

    # braced legs, feet dug in pointing right
    c.rellipse(268, 796, 52, 30, -18, FUR_D)
    c.rellipse(330, 812, 46, 26, -8, FUR_D)
    c.ellipse(322, 824, 34, 15, FUR_D)
    c.ellipse(378, 832, 32, 14, FUR_D)
    c.ellipse(330, 826, 20, 9, PINK)
    c.ellipse(386, 834, 18, 8, PINK)
    for fx in (340, 356, 394, 408):
        c.line(fx, 818, fx + 8, 830, 5, (214, 110, 104))

    # body leaning away from the prize (tilted left)
    c.rellipse(252, 716, 104, 122, 24, FUR)
    c.rellipse(252, 716, 104, 122, 24, FUR)  # keep silhouette solid
    c.rellipse(228, 748, 66, 86, 24, BELLY)
    # back stripe
    c.arc(252, 716, 96, 114, 118, 238, 20, FUR_D, 0.8)

    # arms stretched long toward the rope, straining
    c.curve((298, 676), (336, 684), (352, 694), (362, 702),
            40, 30, FUR)
    c.curve((304, 724), (338, 726), (352, 722), (364, 716),
            38, 28, FUR_D)
    c.circle(366, 704, 20, PINK)                     # paws gripping rope
    c.circle(368, 724, 19, PINK)
    for px, py in ((374, 692), (380, 706), (378, 718), (380, 736)):
        c.line(px - 9, py, px + 5, py + 3, 5, (214, 110, 104))

    # head, thrown back with effort
    c.circle(196, 592, 88, FUR)
    # ears
    for ex, ey in ((132, 520), (248, 508)):
        c.circle(ex, ey, 34, FUR)
        c.circle(ex, ey, 19, PINK)
        c.ring(ex, ey, 34, 34, 5, FUR_D)
    # cheek pouches, stuffed-looking
    c.ellipse(140, 636, 44, 38, FUR)
    c.ellipse(262, 624, 40, 34, FUR)
    c.ellipse(150, 640, 30, 24, BELLY)
    # muzzle
    c.ellipse(196, 640, 52, 40, BELLY)
    c.ellipse(196, 618, 15, 11, (214, 96, 96))       # nose
    # gritted teeth
    c.rect(172, 644, 222, 676, (255, 255, 252))
    c.rect(172, 644, 222, 650, INK)
    c.rect(172, 670, 222, 676, INK)
    c.rect(195, 644, 199, 676, INK)
    c.line(172, 660, 222, 660, 4, (190, 170, 160))
    # squeezed-shut determined eyes + angled brows
    c.arc(142, 584, 24, 16, 200, 340, 9, INK)
    c.arc(248, 580, 24, 16, 200, 340, 9, INK)
    c.line(112, 548, 168, 568, 12, INK)
    c.line(278, 544, 224, 566, 12, INK)
    # blush + whiskers
    c.ellipse(122, 618, 22, 13, PINK, 0.8)
    c.ellipse(272, 610, 20, 12, PINK, 0.8)
    for wy, tilt in ((624, -8), (640, 2), (656, 12)):
        c.line(146, wy, 84, wy + tilt, 4, (160, 120, 90), 0.8)
        c.line(248, wy - 6, 306, wy - 6 - tilt, 4, (160, 120, 90), 0.8)
    # sweat drops flying off
    for x, y, s in ((96, 512, 16), (66, 576, 13), (300, 478, 14),
                    (338, 540, 11)):
        c.poly([(x, y - s * 1.5), (x + s * 0.75, y + s * 0.5),
                (x - s * 0.75, y + s * 0.5)], (120, 196, 232))
        c.circle(x, y + s * 0.45, s * 0.72, (120, 196, 232))
        c.circle(x - s * 0.25, y + s * 0.3, s * 0.22, (225, 245, 255))
    # strain lines radiating from feet and paws
    for x0, y0, x1, y1 in ((400, 800, 430, 782), (412, 842, 446, 842),
                           (120, 812, 92, 836), (108, 762, 74, 756)):
        c.line(x0, y0, x1, y1, 7, INK, 0.5)


def props(c):
    # jam jar the hamster has already raided, lid off
    c.rect(26, 764, 98, 856, (206, 60, 72))
    c.rect(26, 764, 98, 786, (232, 96, 104))
    c.rect(20, 750, 104, 768, (250, 246, 238))
    c.ellipse(62, 752, 42, 9, (226, 218, 204))
    c.ellipse(140, 864, 28, 11, (170, 170, 178))     # lid on the counter
    c.ellipse(140, 860, 28, 10, (196, 196, 204))
    c.circle(140, 858, 6, RED)
    # mug of cocoa, steam curl (no lettering on the mug: plain heart dot)
    c.rect(918, 824, 1000, 916, TEAL)
    c.arc(1000, 870, 24, 28, -80, 80, 12, TEAL)
    c.ellipse(959, 826, 41, 11, (110, 66, 40))
    c.circle(959, 874, 15, (250, 240, 220))
    c.curve((982, 802), (972, 782), (992, 766), (982, 744),
            8, 5, (255, 252, 246), 0.8)
    # crumb trail marking the heroic route so far
    for x, y, r in ((420, 880, 9), (492, 902, 7), (580, 884, 10),
                    (300, 902, 6), (196, 884, 8), (700, 912, 7)):
        c.circle(x, y, r, GOLD)
        c.circle(x - r * 0.3, y - r * 0.3, r * 0.45, GOLD_L)
    # sparkles of triumph near the prize
    for x, y, s in ((600, 500, 20), (828, 512, 16), (716, 462, 13)):
        c.poly([(x, y - s), (x + s * 0.28, y - s * 0.28), (x + s, y),
                (x + s * 0.28, y + s * 0.28), (x, y + s),
                (x - s * 0.28, y + s * 0.28), (x - s, y),
                (x - s * 0.28, y - s * 0.28)], (255, 214, 110))


def finish(c):
    buf = c.buf
    half = OUT / 2.0
    dx2 = [((ox - half) / half) ** 2 for ox in range(OUT)]
    stride = W * 3
    raw = bytearray()
    for oy in range(OUT):
        dy = (oy - half) / half
        dy2 = dy * dy
        row = [0]
        base = oy * SS * stride
        for ox in range(OUT):
            d2 = dx2[ox] + dy2
            v = 0.25 * (1.0 - 0.26 * (d2 - 0.6)) if d2 > 0.6 else 0.25
            i = base + ox * 6
            j = i + stride
            row.append(int((buf[i] + buf[i + 3] + buf[j] + buf[j + 3]) * v))
            row.append(int((buf[i + 1] + buf[i + 4] + buf[j + 1]
                            + buf[j + 4]) * v))
            row.append(int((buf[i + 2] + buf[i + 5] + buf[j + 2]
                            + buf[j + 5]) * v))
        raw += bytes(row)
    return bytes(raw)


def png_bytes(raw):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", OUT, OUT, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main():
    c = Canvas()
    kitchen(c)
    counter(c)
    croissant(c)
    hamster(c)
    props(c)
    data = png_bytes(finish(c))

    path = os.environ.get("OUTPUT_PATH")
    if not path:
        out_dir = os.environ.get("OUTPUT_DIR")
        if out_dir:
            path = os.path.join(out_dir, "entry.png")
        elif os.path.isdir("/output"):
            path = "/output/entry.png"
        else:
            path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "entry.png")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    print(path)


if __name__ == "__main__":
    main()
