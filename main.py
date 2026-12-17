#!/usr/bin/env python3
"""The Leaning Loaf: a friendly robot trying to bake bread.

One deterministic, stdlib-only picture, 1024x1024: a tiny earnest
kitchen robot, dusted head-to-toe in flour and wearing a tipped chef
hat, hugs a hilariously lopsided sourdough loaf twice its height to
stop it toppling over -- cheek squished against the crust, one eye
squeezed shut with effort, the other wide and proud, feet braced and
sliding through spilled flour. A small scanline rasteriser renders at
2x and box-downscales; a zlib PNG writer emits /output/entry.png
(argv[1] or $MAKEFUN_OUTPUT_DIR redirects it for local testing).
No network, no random, no clock, no model call.
"""
import math
import os
import struct
import sys
import zlib

SIZE = 1024
SS = 2
W = SIZE * SS
H = SIZE * SS


def blend(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    """RGB framebuffer with span fills; coordinates in 1024-space."""

    def __init__(self, colour):
        self.px = bytearray(bytes(colour) * (W * H))

    def _span(self, y, x0, x1, colour, alpha=255):
        if y < 0 or y >= H:
            return
        x0 = max(0, int(x0))
        x1 = min(W - 1, int(x1))
        if x1 < x0:
            return
        row = y * W * 3
        if alpha >= 255:
            self.px[row + x0 * 3:row + (x1 + 1) * 3] = \
                bytes(colour) * (x1 - x0 + 1)
        else:
            inv = 255 - alpha
            for x in range(x0, x1 + 1):
                i = row + x * 3
                self.px[i] = (colour[0] * alpha + self.px[i] * inv) // 255
                self.px[i + 1] = (colour[1] * alpha
                                  + self.px[i + 1] * inv) // 255
                self.px[i + 2] = (colour[2] * alpha
                                  + self.px[i + 2] * inv) // 255

    def rect(self, x, y, w, h, colour, alpha=255):
        for yy in range(int(y * SS), int((y + h) * SS)):
            self._span(yy, x * SS, (x + w) * SS - 1, colour, alpha)

    def vgrad(self, x, y, w, h, top, bottom):
        for yy in range(int(y * SS), int((y + h) * SS)):
            t = (yy / SS - y) / max(h, 1)
            self._span(yy, x * SS, (x + w) * SS - 1, blend(top, bottom, t))

    def ellipse(self, cx, cy, rx, ry, colour, alpha=255):
        for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
            t = ((yy / SS) - cy) / ry
            if abs(t) >= 1.0:
                continue
            dx = rx * math.sqrt(1.0 - t * t)
            self._span(yy, (cx - dx) * SS, (cx + dx) * SS - 1,
                       colour, alpha)

    def circle(self, cx, cy, r, colour, alpha=255):
        self.ellipse(cx, cy, r, r, colour, alpha)

    def polygon(self, points, colour, alpha=255):
        pts = [(x * SS, y * SS) for x, y in points]
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys)), int(max(ys)) + 1):
            xs = []
            for i in range(len(pts)):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % len(pts)]
                if (y0 <= yy < y1) or (y1 <= yy < y0):
                    xs.append(x0 + (yy - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._span(yy, xs[i], xs[i + 1] - 1, colour, alpha)

    def blob(self, points, colour, alpha=255, rounds=3):
        """Chaikin-smoothed closed shape: soft cartoon silhouettes."""
        pts = list(points)
        for _ in range(rounds):
            out = []
            for i in range(len(pts)):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % len(pts)]
                out.append((x0 * 0.75 + x1 * 0.25, y0 * 0.75 + y1 * 0.25))
                out.append((x0 * 0.25 + x1 * 0.75, y0 * 0.25 + y1 * 0.75))
            pts = out
        self.polygon(pts, colour, alpha)

    def line(self, x0, y0, x1, y1, width, colour, alpha=255):
        steps = max(2, int(math.hypot(x1 - x0, y1 - y0) * SS))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t,
                        width / 2, colour, alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, width, colour, alpha=255):
        steps = max(8, int(abs(a1 - a0) * max(rx, ry) / 4))
        prev = None
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
            if prev:
                self.line(prev[0], prev[1], p[0], p[1], width, colour, alpha)
            prev = p

    def rrect(self, x, y, w, h, r, colour, alpha=255):
        self.rect(x + r, y, w - 2 * r, h, colour, alpha)
        self.rect(x, y + r, w, h - 2 * r, colour, alpha)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, colour, alpha)

    def glow(self, cx, cy, r, colour, alpha=70):
        for i in range(6, 0, -1):
            self.circle(cx, cy, r * i / 6, colour, alpha // 3)


# palette
TEAL = (58, 146, 150)
TEAL_DARK = (34, 100, 108)
TEAL_LIGHT = (116, 192, 188)
CREAM = (255, 243, 222)
FLOUR = (255, 252, 246)
CRUST = (198, 120, 54)
CRUST_DARK = (146, 78, 34)
CRUST_LIGHT = (228, 160, 82)
RED = (204, 80, 60)
AMBER = (255, 196, 84)
INK = (64, 42, 34)


def draw():
    c = Canvas((250, 222, 182))
    # ---- warm, simple kitchen: one glow disc, wooden floor ----
    c.vgrad(0, 0, 1024, 856, (254, 232, 196), (242, 196, 146))
    c.glow(540, 470, 500, (255, 242, 206), 66)
    c.circle(540, 470, 392, (255, 240, 202), 90)
    c.vgrad(0, 856, 1024, 168, (182, 118, 74), (142, 86, 54))
    c.rect(0, 848, 1024, 12, (202, 140, 90))
    for x in range(40, 1024, 210):
        c.line(x, 872, x - 52, 1024, 5, (126, 76, 48), 110)
    # two quiet background hints only: window arch + shelf jars
    c.rrect(52, 84, 196, 320, 94, (150, 100, 66), 200)
    c.rrect(68, 100, 164, 288, 80, (255, 238, 196), 220)
    c.circle(124, 178, 36, (255, 208, 116), 220)
    c.rect(142, 100, 12, 288, (150, 100, 66), 200)
    c.rect(68, 238, 164, 12, (150, 100, 66), 200)
    c.rect(792, 168, 190, 16, (152, 102, 66), 190)
    for jx, jc in ((822, (198, 88, 68)), (896, (92, 142, 134))):
        c.rrect(jx, 104, 52, 64, 14, jc, 200)
        c.rrect(jx + 7, 90, 38, 17, 7, (124, 80, 54), 200)

    # soft ground shadow under both heroes
    c.ellipse(560, 946, 392, 48, (112, 64, 38), 105)
    c.ellipse(560, 940, 300, 36, (98, 54, 34), 105)

    # ================= THE LOAF: giant, leaning, lopsided ============
    # top droops left over the robot; right side bulges; base slumps
    loaf = [(548, 868), (500, 716), (484, 556), (500, 408), (556, 282),
            (652, 190), (788, 168), (900, 262), (950, 448), (944, 668),
            (900, 836), (760, 884), (632, 886)]
    c.blob([(x + 10, y + 14) for x, y in loaf], CRUST_DARK)
    c.blob(loaf, CRUST)
    inner = [(576, 842), (534, 704), (520, 558), (534, 420), (584, 306),
             (668, 224), (784, 204), (874, 288), (920, 460), (912, 656),
             (872, 806), (752, 848), (648, 850)]
    c.blob(inner, CRUST_LIGHT)
    # baked sheen + darker slump fold where it leans
    c.ellipse(742, 300, 150, 62, (246, 192, 110), 120)
    c.arc(612, 470, 66, 150, math.pi * 0.62, math.pi * 1.38, 15, CRUST_DARK)
    c.arc(640, 470, 52, 128, math.pi * 0.66, math.pi * 1.34, 9,
          (172, 98, 44))
    # scoring slashes: pale, proud, slightly crooked like the loaf
    for sx, sy, sr in ((700, 330, 66), (806, 420, 60), (742, 540, 64),
                       (838, 640, 52)):
        c.arc(sx, sy, sr, sr * 0.46, math.pi * 1.06, math.pi * 1.74, 20,
              (252, 232, 190))
        c.arc(sx, sy + 11, sr, sr * 0.46, math.pi * 1.1, math.pi * 1.7, 8,
              (208, 150, 82))
    # flour dusting on the crust
    c.ellipse(726, 232, 104, 24, FLOUR, 125)
    c.ellipse(862, 330, 56, 20, FLOUR, 105)
    c.ellipse(620, 640, 44, 60, FLOUR, 90)
    # little flour handprints where small hands have been pushing
    for hx, hy in ((628, 596), (656, 724)):
        c.ellipse(hx, hy, 24, 22, FLOUR, 200)
        for fx, fy in ((-24, -18), (-9, -25), (8, -26), (23, -19)):
            c.ellipse(hx + fx, hy + fy, 8, 10, FLOUR, 200)
    # steam puffs: fresh out of the oven (soft blobs, never glyph-like)
    for sx, sy in ((640, 140), (776, 116), (884, 188)):
        c.ellipse(sx, sy, 20, 30, (255, 250, 242), 150)
        c.ellipse(sx + 14, sy - 38, 14, 22, (255, 250, 242), 110)
        c.ellipse(sx + 4, sy - 68, 9, 15, (255, 250, 242), 75)

    # ================= THE ROBOT: tiny, hugging, braced ===============
    # legs first: braced wide, sliding left through the flour
    c.line(330, 800, 252, 892, 54, TEAL_DARK)
    c.line(428, 806, 478, 884, 54, TEAL_DARK)
    c.ellipse(226, 916, 66, 27, RED)
    c.ellipse(226, 903, 58, 20, (224, 104, 72))
    c.ellipse(508, 906, 62, 26, RED)
    c.ellipse(508, 894, 54, 19, (224, 104, 72))
    # flour smears the shoes have skidded through
    c.ellipse(196, 940, 86, 14, FLOUR, 165)
    c.ellipse(492, 934, 78, 13, FLOUR, 150)
    c.ellipse(240, 922, 52, 10, FLOUR, 140)

    # far arm wrapping around the loaf's slump (behind the body)
    c.line(452, 640, 574, 712, 52, TEAL_DARK)
    c.circle(574, 712, 30, TEAL_DARK)
    for fx in (-18, 0, 18):
        c.ellipse(574 + fx, 742, 10, 15, TEAL_DARK)
        c.ellipse(574 + fx, 752, 9, 8, FLOUR, 210)

    # round teal body leaning into the loaf
    c.ellipse(374, 692, 166, 170, TEAL_DARK)
    c.ellipse(364, 680, 160, 164, TEAL)
    c.ellipse(312, 606, 86, 72, TEAL_LIGHT, 140)
    # apron, flour-dusted, red straps and trim
    c.blob([(282, 612), (452, 600), (478, 822), (262, 828)],
           (250, 238, 214))
    c.blob([(282, 612), (452, 600), (460, 672), (274, 680)], FLOUR, 175)
    c.line(290, 626, 272, 816, 9, RED, 200)
    c.line(448, 616, 470, 810, 9, RED, 200)
    c.rrect(322, 724, 100, 74, 14, (240, 222, 192))
    c.line(322, 724, 422, 724, 7, (206, 178, 142))
    for sx in range(334, 410, 16):
        c.line(sx, 740, sx + 8, 740, 4, (196, 164, 124), 170)
    c.ellipse(320, 692, 28, 21, FLOUR, 190)
    c.ellipse(438, 782, 42, 23, FLOUR, 190)
    c.circle(368, 646, 13, RED)
    c.glow(368, 646, 30, (255, 196, 96), 70)
    c.circle(368, 646, 8, (255, 226, 150))

    # near arm hugging high, hand flat on the crust
    c.line(440, 596, 556, 540, 56, TEAL)
    c.line(470, 578, 486, 612, 8, TEAL_DARK, 170)
    c.line(514, 556, 528, 590, 8, TEAL_DARK, 170)
    c.circle(556, 540, 31, TEAL)
    for fx, fy in ((-26, -14), (-10, -28), (9, -30), (26, -18)):
        c.ellipse(556 + fx, 540 + fy, 10, 15, TEAL)
        c.ellipse(556 + fx, 532 + fy, 9, 9, FLOUR, 215)
    c.circle(548, 548, 16, FLOUR, 200)  # floury palm

    # ---- head: big, charming, cheek squished toward the loaf ----
    c.circle(356, 424, 168, TEAL_DARK)
    c.circle(348, 414, 162, TEAL)
    c.ellipse(292, 338, 88, 58, TEAL_LIGHT, 135)
    # ear dials
    for ex in (188, 516):
        c.circle(ex, 434, 34, RED)
        c.circle(ex, 434, 20, (240, 170, 84))
        c.line(ex - 12, 434, ex + 12, 434, 7, (160, 74, 42))
        c.line(ex, 422, ex, 446, 7, (160, 74, 42))
        c.circle(ex, 434, 6, (255, 226, 170))
    # dome seam + rivets
    c.arc(356, 424, 154, 154, math.pi * 1.16, math.pi * 1.84, 6,
          TEAL_DARK, 150)
    for rx, ry in ((242, 316), (356, 274), (470, 316)):
        c.circle(rx, ry, 7, (244, 200, 120))
    # face plate, pushed a little right by the squish
    c.ellipse(362, 440, 134, 120, CREAM)
    c.ellipse(362, 454, 134, 106, (255, 236, 210))
    # flour across forehead, nose and the squished cheek
    c.ellipse(306, 356, 76, 32, FLOUR, 225)
    c.ellipse(414, 346, 50, 23, FLOUR, 200)
    c.ellipse(478, 470, 34, 62, FLOUR, 185)
    c.ellipse(254, 478, 36, 50, FLOUR, 170)
    for fx, fy, fr in ((282, 392, 9), (438, 384, 7), (332, 332, 8),
                       (492, 540, 8)):
        c.circle(fx, fy, fr, FLOUR, 220)
    # rosy cheeks, the right one squished flat against the bread
    c.ellipse(268, 500, 33, 20, (248, 150, 128), 175)
    c.ellipse(472, 506, 24, 30, (248, 140, 118), 195)
    # brows: one hopeful, one straining
    c.arc(306, 408, 42, 28, math.pi * 1.12, math.pi * 1.88, 11, TEAL_DARK)
    c.line(402, 396, 458, 412, 11, TEAL_DARK)
    # left eye: huge, amber, proud, straight at the viewer
    c.glow(306, 444, 60, (255, 190, 80), 95)
    c.ellipse(306, 446, 41, 45, AMBER)
    c.ellipse(306, 450, 24, 27, (146, 78, 30))
    c.circle(294, 434, 10, (255, 248, 225))
    c.circle(316, 462, 5, (255, 248, 225), 210)
    c.arc(306, 446, 43, 46, math.pi * 1.04, math.pi * 1.96, 8, TEAL_DARK)
    # right eye: squeezed shut with effort, happy strain
    c.arc(432, 452, 34, 24, math.pi * 1.08, math.pi * 1.92, 12, INK)
    c.line(404, 476, 392, 488, 7, INK)
    c.line(460, 476, 472, 488, 7, INK)
    # nose + open proud grin, slightly lopsided like the loaf
    c.ellipse(368, 488, 12, 9, (232, 150, 96))
    c.circle(364, 484, 6, FLOUR, 220)
    c.blob([(318, 516), (366, 556), (424, 524), (414, 508), (368, 528),
            (330, 506)], (120, 58, 48))
    c.ellipse(372, 538, 24, 11, (232, 116, 104))

    # ---- chef hat, tipped hard to the left by the lean ----
    c.blob([(196, 300), (216, 216), (282, 176), (352, 196), (392, 252),
            (368, 306), (280, 322)], FLOUR)
    c.circle(238, 232, 52, FLOUR)
    c.circle(312, 206, 58, FLOUR)
    c.circle(372, 248, 44, FLOUR)
    c.ellipse(300, 216, 66, 30, (255, 255, 255), 160)
    c.blob([(202, 308), (372, 282), (382, 330), (214, 356)],
           (240, 228, 206))
    c.line(222, 330, 366, 306, 6, (214, 196, 168), 180)
    c.ellipse(262, 268, 30, 18, (236, 222, 198), 170)

    # ---- small props: tipped flour sack + rolling pin ----
    c.ellipse(132, 930, 104, 27, FLOUR, 230)
    c.polygon([(56, 924), (64, 824), (84, 784), (108, 808), (134, 776),
               (160, 806), (184, 786), (202, 852), (188, 924)],
              (224, 198, 158))
    c.ellipse(130, 826, 42, 14, FLOUR, 235)
    c.rrect(92, 852, 82, 52, 10, (250, 240, 220))
    c.line(133, 862, 133, 896, 6, (196, 140, 84))
    for wy in (868, 879, 890):
        c.line(133, wy, 119, wy - 8, 6, (206, 154, 92))
        c.line(133, wy, 147, wy - 8, 6, (206, 154, 92))
    # rolling pin resting in the flour, bottom right
    c.line(742, 946, 918, 922, 34, (222, 178, 128))
    c.line(742, 946, 918, 922, 12, (240, 204, 156))
    c.line(706, 952, 744, 946, 16, (176, 122, 78))
    c.line(916, 922, 954, 916, 16, (176, 122, 78))
    c.ellipse(830, 934, 60, 13, FLOUR, 200)
    # flour puffs hanging in the air + footprints
    for px, py, pr, pa in ((196, 640, 30, 115), (164, 578, 21, 95),
                           (520, 300, 20, 100), (960, 620, 24, 90)):
        c.circle(px, py, pr, FLOUR, pa)
        c.circle(px + pr // 2, py + 8, pr * 2 // 3, FLOUR, pa)
    for fx, fy in ((330, 968), (612, 972), (700, 958)):
        c.ellipse(fx, fy, 26, 12, FLOUR, 150)

    # gentle vignette to hold the focal point
    for i in range(10):
        inset = i * 14
        c.rect(0, inset, 1024, 14, (120, 66, 36), 13)
        c.rect(0, 1024 - inset - 14, 1024, 14, (120, 66, 36), 13)
        c.rect(inset, 0, 14, 1024, (120, 66, 36), 13)
        c.rect(1024 - inset - 14, 0, 14, 1024, (120, 66, 36), 13)
    return c


def write_png(canvas, path):
    raw = bytearray()
    px = canvas.px
    for y in range(SIZE):
        raw.append(0)
        for x in range(SIZE):
            acc = [0, 0, 0]
            for dy in range(SS):
                base = ((y * SS + dy) * W + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    acc[0] += px[i]
                    acc[1] += px[i + 1]
                    acc[2] += px[i + 2]
            n = SS * SS
            raw += bytes((acc[0] // n, acc[1] // n, acc[2] // n))

    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body
                + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE,
                                         8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    if len(sys.argv) > 1:
        path = sys.argv[1]
    elif os.environ.get("MAKEFUN_OUTPUT_DIR"):
        path = os.path.join(os.environ["MAKEFUN_OUTPUT_DIR"], "entry.png")
    else:
        path = "/output/entry.png"
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    size = write_png(draw(), path)
    print(f"wrote {path} ({size} bytes, {SIZE}x{SIZE})")


if __name__ == "__main__":
    main()
