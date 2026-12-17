#!/usr/bin/env python3
"""A caption-free comic scene drawn with a tiny pure-stdlib rasterizer.

The world's most useless alarm clock has tried everything: it shouts through
a megaphone, tickles with a feather, and is being squashed flat by one huge
sleepy paw. The orange cat sleeps on, blissfully, belly up.
Output: /output/entry.png (1024x1024), no text anywhere in the picture.
"""
import math
import os
import struct
import zlib

SS = 2                      # supersampling factor for smooth edges
W = H = 1024
CW, CH = W * SS, H * SS
buf = bytearray(CW * CH * 3)

INK = (43, 32, 48)
WALL_TOP = (38, 92, 110)
WALL_BOT = (86, 150, 150)
FLOOR = (104, 72, 84)
MATTRESS = (250, 238, 214)
BLANKET = (64, 140, 160)
BLANKET2 = (240, 120, 110)
PILLOW = (255, 250, 238)
CAT = (245, 140, 45)
CAT_DARK = (205, 95, 25)
CAT_CREAM = (255, 228, 190)
PINK = (250, 160, 165)
RED = (225, 55, 60)
RED_DARK = (170, 35, 45)
CREAM = (255, 246, 220)
GOLD = (250, 190, 60)
TEAL = (40, 170, 170)
BLUE = (90, 170, 235)
WHITE = (255, 255, 255)
GREY = (150, 155, 170)


def _row(y, x0, x1, color):
    if y < 0 or y >= CH:
        return
    x0 = max(0, x0)
    x1 = min(CW - 1, x1)
    if x1 < x0:
        return
    i = (y * CW + x0) * 3
    buf[i:i + (x1 - x0 + 1) * 3] = bytes(color) * (x1 - x0 + 1)


def rect(x, y, w, h, color):
    for yy in range(int(y * SS), int((y + h) * SS)):
        _row(yy, int(x * SS), int((x + w) * SS) - 1, color)


def ellipse(cx, cy, rx, ry, color, rot=0.0):
    """Filled ellipse, optionally rotated (radians)."""
    cr, sr = math.cos(rot), math.sin(rot)
    ext = math.hypot(rx, ry)
    y0, y1 = int((cy - ext) * SS), int((cy + ext) * SS)
    for yy in range(y0, y1 + 1):
        py = yy / SS - cy
        # solve for x range of the rotated ellipse on this scanline
        # (x cr + y sr)^2/rx^2 + (-x sr + y cr)^2/ry^2 <= 1  ->  a x^2 + b x + c <= 0
        a = (cr / rx) ** 2 + (sr / ry) ** 2
        b = 2 * py * (cr * sr / rx ** 2 - sr * cr / ry ** 2)
        c = (py * sr / rx) ** 2 + (py * cr / ry) ** 2 - 1
        disc = b * b - 4 * a * c
        if disc < 0:
            continue
        sq = math.sqrt(disc)
        xa = (-b - sq) / (2 * a) + cx
        xb = (-b + sq) / (2 * a) + cx
        _row(yy, int(xa * SS), int(xb * SS), color)


def circle(cx, cy, r, color):
    ellipse(cx, cy, r, r, color)


def polygon(points, color):
    """Scanline-filled polygon; points in image coordinates."""
    ys = [p[1] for p in points]
    y0, y1 = int(min(ys) * SS), int(max(ys) * SS)
    n = len(points)
    for yy in range(y0, y1 + 1):
        py = yy / SS
        xs = []
        for i in range(n):
            x1, yy1 = points[i]
            x2, yy2 = points[(i + 1) % n]
            if (yy1 <= py < yy2) or (yy2 <= py < yy1):
                xs.append(x1 + (py - yy1) * (x2 - x1) / (yy2 - yy1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _row(yy, int(xs[i] * SS), int(xs[i + 1] * SS), color)


def thick_line(x1, y1, x2, y2, width, color):
    """Capsule stroke between two points."""
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / length * width / 2, dx / length * width / 2
    polygon([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
             (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color)
    circle(x1, y1, width / 2, color)
    circle(x2, y2, width / 2, color)


def polyline(points, width, color):
    for a, b in zip(points, points[1:]):
        thick_line(a[0], a[1], b[0], b[1], width, color)


def arc(cx, cy, r, a0, a1, width, color, ry=None):
    ry = r if ry is None else ry
    steps = max(12, int(abs(a1 - a0) * r / 4))
    pts = [(cx + r * math.cos(a0 + (a1 - a0) * i / steps),
            cy + ry * math.sin(a0 + (a1 - a0) * i / steps))
           for i in range(steps + 1)]
    polyline(pts, width, color)


def outlined_ellipse(cx, cy, rx, ry, fill, rot=0.0, ow=7):
    ellipse(cx, cy, rx + ow, ry + ow, INK, rot)
    ellipse(cx, cy, rx, ry, fill, rot)


def outlined_circle(cx, cy, r, fill, ow=7):
    circle(cx, cy, r + ow, INK)
    circle(cx, cy, r, fill)


def outlined_polygon(points, fill, ow=7):
    cx = sum(p[0] for p in points) / len(points)
    cy = sum(p[1] for p in points) / len(points)
    big = []
    for x, y in points:
        d = math.hypot(x - cx, y - cy) or 1.0
        big.append((x + (x - cx) / d * ow, y + (y - cy) / d * ow))
    polygon(big, INK)
    polygon(points, fill)


def background():
    # wall gradient
    for y in range(720):
        t = y / 720
        col = tuple(int(WALL_TOP[i] + (WALL_BOT[i] - WALL_TOP[i]) * t)
                    for i in range(3))
        rect(0, y, W, 1.2, col)
    # round window with a smug morning sun, top right
    outlined_circle(858, 168, 118, (255, 214, 110), ow=9)
    circle(858, 168, 96, (255, 228, 150))
    for k in range(8):
        a = k * math.pi / 4 + 0.2
        thick_line(858 + 128 * math.cos(a), 168 + 128 * math.sin(a),
                   858 + 158 * math.cos(a), 168 + 158 * math.sin(a), 13, GOLD)
    arc(828, 158, 20, math.pi * 1.08, math.pi * 1.92, 8, INK)   # sun eye
    arc(888, 158, 20, math.pi * 1.08, math.pi * 1.92, 8, INK)   # sun eye
    arc(858, 182, 30, math.pi * 0.15, math.pi * 0.85, 8, INK)   # sun grin
    circle(800, 196, 15, (255, 170, 130))
    circle(916, 196, 15, (255, 170, 130))
    # a few sleepy stars the sun has not chased off yet
    for sx, sy, s in [(120, 110, 16), (300, 70, 12), (520, 120, 14), (650, 60, 10)]:
        polyline([(sx - s, sy), (sx + s, sy)], 7, (255, 240, 190))
        polyline([(sx, sy - s), (sx, sy + s)], 7, (255, 240, 190))
    # floor and rug
    rect(0, 720, W, H - 720, FLOOR)
    ellipse(512, 950, 470, 95, (140, 90, 110))
    ellipse(512, 950, 400, 74, (165, 105, 125))


def bed():
    # mattress the cat has completely taken over
    outlined_polygon([(70, 700), (985, 700), (1010, 880), (45, 880)], MATTRESS, ow=8)
    # blanket, shoved down to the foot of the bed by the sprawl
    outlined_polygon([(45, 812), (1010, 812), (1010, 880), (45, 880)], BLANKET, ow=8)
    for i in range(6):
        x = 120 + i * 160
        thick_line(x, 820, x - 26, 874, 16, BLANKET2)
    # enormous pillow under the cat's head
    outlined_ellipse(800, 560, 215, 105, PILLOW, rot=-0.10, ow=8)
    outlined_ellipse(800, 560, 178, 78, (255, 244, 224), rot=-0.10, ow=0)
    # squashed little pillow remnant under the clock
    outlined_ellipse(215, 712, 150, 42, PILLOW, rot=0.05, ow=7)


def cat():
    # tail draped off the bed, tip twitching in a dream
    polyline([(940, 700), (985, 790), (960, 885), (905, 925)], 52, INK)
    polyline([(940, 700), (985, 790), (960, 885), (905, 925)], 38, CAT)
    for tx, ty in [(978, 815), (962, 872)]:
        thick_line(tx - 20, ty - 8, tx + 16, ty + 12, 13, CAT_DARK)
    circle(905, 925, 27, CAT_CREAM)
    # huge belly-up body
    outlined_ellipse(640, 640, 345, 205, CAT, rot=-0.06, ow=9)
    outlined_ellipse(650, 672, 225, 138, CAT_CREAM, rot=-0.06, ow=0)
    # belly stripes
    for bx, by, ang in [(470, 545, 0.5), (560, 515, 0.25), (770, 520, -0.3),
                        (855, 565, -0.55)]:
        thick_line(bx, by, bx + 34 * math.sin(ang), by + 52, 17, CAT_DARK)
    # back leg kicked straight up in the air, toes curled
    polyline([(845, 585), (905, 470), (925, 380)], 86, INK)
    polyline([(845, 585), (905, 470), (925, 380)], 68, CAT)
    outlined_ellipse(930, 352, 56, 66, CAT, rot=0.25, ow=8)
    ellipse(930, 360, 34, 42, PINK, rot=0.25)
    for tx, ty in [(898, 302), (930, 292), (962, 304)]:
        outlined_circle(tx, ty, 17, CAT, ow=6)
        circle(tx, ty, 9, PINK)
    # head sunk into the pillow
    # ears first (one folded flat against the noise)
    outlined_polygon([(668, 428), (640, 322), (748, 372)], CAT, ow=8)
    polygon([(678, 410), (662, 348), (724, 380)], PINK)
    outlined_polygon([(858, 352), (952, 402), (862, 448)], CAT, ow=8)
    polygon([(866, 380), (922, 404), (868, 428)], PINK)
    outlined_circle(790, 468, 152, CAT, ow=9)
    # forehead stripes
    for fx in (748, 790, 832):
        thick_line(fx, 330, fx + (fx - 790) // 6, 378, 15, CAT_DARK)
    # cream muzzle
    ellipse(790, 548, 92, 62, CAT_CREAM)
    # blissfully shut eyes, curving down
    arc(716, 452, 34, math.pi * 0.12, math.pi * 0.88, 11, INK)
    arc(864, 452, 34, math.pi * 0.12, math.pi * 0.88, 11, INK)
    # nose and a tiny contented mouth, one fang poking out
    outlined_polygon([(772, 518), (808, 518), (790, 540)], PINK, ow=5)
    arc(768, 540, 24, math.pi * 0.1, math.pi * 0.95, 8, INK)
    arc(814, 540, 24, math.pi * 0.05, math.pi * 0.9, 8, INK)
    outlined_polygon([(742, 560), (760, 560), (750, 590)], WHITE, ow=4)
    # drool bubble at the corner of the mouth
    outlined_circle(706, 572, 20, (190, 230, 250), ow=5)
    circle(698, 564, 6, WHITE)
    # whiskers, utterly unbothered
    for wy, tilt in [(520, -14), (545, 0), (570, 14)]:
        thick_line(700, wy, 592, wy + tilt, 6, WHITE)
        thick_line(880, wy, 988, wy + tilt, 6, WHITE)
    # rosy cheek
    ellipse(672, 522, 30, 18, (250, 175, 140))
    ellipse(908, 522, 30, 18, (250, 175, 140))
    # sleep bubbles drifting up and away from the nose
    for bx, by, br in [(716, 306, 15), (668, 252, 21), (606, 188, 28)]:
        outlined_circle(bx, by, br, (200, 235, 252), ow=5)
        circle(bx - br // 3, by - br // 3, max(4, br // 4), WHITE)
    # front paw flopped over its own face: the universal do-not-disturb sign,
    # drawn last so it lies across the forehead and one shut eye
    polyline([(712, 572), (726, 486), (772, 428)], 74, INK)
    polyline([(712, 572), (726, 486), (772, 428)], 57, CAT)
    outlined_ellipse(796, 418, 60, 45, CAT, rot=-0.45, ow=8)
    for i in range(3):
        thick_line(770 + i * 25, 396 + i * 7, 778 + i * 25, 422 + i * 7, 7, CAT_DARK)
    ellipse(796, 424, 30, 20, PINK, rot=-0.45)


def clock():
    cx, cy, r = 238, 545, 138
    # legs braced, leaning its whole body into the effort
    polyline([(185, 665), (150, 735), (118, 742)], 30, INK)
    polyline([(300, 665), (330, 730), (366, 724)], 30, INK)
    outlined_ellipse(112, 748, 40, 17, RED_DARK, ow=6)
    outlined_ellipse(374, 730, 40, 17, RED_DARK, ow=6)
    # twin bells, one bent from overwork, hammer between them mid-rattle
    outlined_ellipse(148, 408, 62, 44, GOLD, rot=-0.55, ow=8)
    outlined_ellipse(332, 420, 62, 40, GOLD, rot=0.85, ow=8)
    thick_line(180, 448, 205, 488, 16, INK)
    thick_line(300, 455, 278, 490, 16, INK)
    polyline([(240, 452), (222, 398)], 15, INK)
    outlined_circle(218, 390, 24, RED, ow=7)
    # rattle motion arcs around the bells
    arc(120, 400, 92, math.pi * 0.95, math.pi * 1.55, 10, WHITE)
    arc(120, 400, 122, math.pi * 1.0, math.pi * 1.5, 10, WHITE)
    arc(360, 415, 92, math.pi * 1.45, math.pi * 2.05, 10, WHITE)
    arc(360, 415, 122, math.pi * 1.5, math.pi * 2.0, 10, WHITE)
    # body
    outlined_circle(cx, cy, r, RED, ow=10)
    outlined_circle(cx, cy, r - 30, CREAM, ow=6)
    # tick dots only, no numerals anywhere
    for k in range(12):
        a = k * math.pi / 6
        big = k % 3 == 0
        circle(cx + (r - 52) * math.cos(a), cy + (r - 52) * math.sin(a),
               10 if big else 6, INK)
    # hands pointing at far-too-late, spinning blur behind them
    arc(cx, cy, 58, -2.4, -0.6, 9, GREY)
    thick_line(cx, cy, cx + 8, cy - 78, 15, INK)
    thick_line(cx, cy, cx + 66, cy + 34, 12, INK)
    outlined_circle(cx, cy, 15, RED, ow=5)
    # bulging eyes staring at the cat, veins of effort
    outlined_circle(196, 492, 27, WHITE, ow=6)
    outlined_circle(272, 492, 27, WHITE, ow=6)
    circle(208, 492, 11, INK)
    circle(284, 492, 11, INK)
    circle(212, 487, 4, WHITE)
    circle(288, 487, 4, WHITE)
    polyline([(172, 452), (196, 464), (218, 452)], 9, INK)   # strained brow
    polyline([(250, 452), (272, 464), (294, 452)], 9, INK)
    # wide open shouting mouth
    outlined_ellipse(238, 606, 40, 34, (120, 30, 45), ow=7)
    ellipse(238, 624, 26, 15, PINK)
    # sweat flying off in every direction
    for sx, sy, ang in [(96, 500, 2.6), (110, 590, 3.0), (372, 520, 0.5),
                        (352, 618, 0.1), (150, 340, 2.2), (330, 330, 0.9)]:
        dx, dy = math.cos(ang), math.sin(ang)
        outlined_polygon([(sx + 26 * dx, sy + 26 * dy),
                          (sx - 14 * dy - 8 * dx, sy + 14 * dx - 8 * dy),
                          (sx + 14 * dy - 8 * dx, sy - 14 * dx - 8 * dy)],
                         BLUE, ow=4)
    # left arm reaching out with the megaphone (drawn later, over the paw)
    polyline([(345, 575), (425, 560), (478, 540)], 34, INK)
    polyline([(345, 575), (425, 560), (478, 540)], 21, RED)
    # right arm stretched impossibly long, tickling the belly with a feather
    polyline([(150, 610), (120, 700), (210, 760), (360, 742), (468, 688)], 32, INK)
    polyline([(150, 610), (120, 700), (210, 760), (360, 742), (468, 688)], 20, RED)
    outlined_circle(478, 684, 24, CREAM, ow=6)
    # the feather: a tapered plume with barbs, tickling the belly
    polyline([(492, 676), (560, 630)], 9, (120, 80, 50))
    outlined_polygon([(548, 646), (586, 572), (646, 556), (652, 606),
                      (606, 652), (564, 660)], (190, 150, 240), ow=6)
    polyline([(560, 640), (632, 578)], 6, INK)
    for i in range(4):
        t = 0.18 + i * 0.2
        bx, by = 560 + 72 * t, 640 - 62 * t
        thick_line(bx, by, bx - 6, by - 30, 6, INK)
        thick_line(bx, by, bx + 26, by + 12, 6, INK)


def props():
    # evidence of everything already tried, scattered on the floor
    # tipped-over empty coffee cup
    outlined_polygon([(120, 905), (205, 888), (218, 940), (138, 958)], WHITE, ow=7)
    arc(226, 918, 24, -1.2, 1.2, 10, INK)
    ellipse(300, 952, 62, 13, (110, 70, 45))
    # a drum it has been banging, sticks dropped
    outlined_polygon([(392, 884), (512, 884), (512, 962), (392, 962)], RED, ow=8)
    outlined_ellipse(452, 884, 60, 17, CREAM, ow=6)
    for i in range(4):
        x = 408 + i * 30
        polyline([(x, 896), (x + 15, 924), (x, 952)], 8, GOLD)
    thick_line(360, 975, 448, 940, 12, (150, 105, 60))
    circle(456, 937, 14, CREAM)
    thick_line(540, 978, 470, 946, 12, (150, 105, 60))
    circle(462, 943, 14, CREAM)
    # cymbals, one still wobbling upright
    outlined_ellipse(640, 952, 74, 20, GOLD, rot=-0.08, ow=7)
    outlined_ellipse(748, 918, 66, 18, GOLD, rot=0.5, ow=7)
    arc(748, 918, 92, -2.6, -1.9, 8, WHITE)
    # an empty water bucket, already poured, to no effect
    outlined_polygon([(828, 886), (928, 886), (912, 968), (844, 968)], GREY, ow=8)
    arc(878, 886, 50, math.pi, math.pi * 2, 9, INK, ry=34)
    ellipse(878, 886, 50, 12, (110, 115, 130))
    ellipse(878, 986, 84, 13, BLUE)


def squashing_paw():
    # the cat's other front paw rests on top of the clock like a snooze
    # button, pressing it down; the clock strains underneath
    polyline([(560, 560), (440, 470), (330, 428)], 92, INK)
    polyline([(560, 560), (440, 470), (330, 428)], 74, CAT)
    for px, py in [(470, 492), (520, 528)]:
        thick_line(px - 8, py - 30, px + 14, py + 26, 15, CAT_DARK)
    outlined_ellipse(292, 424, 84, 52, CAT, rot=-0.28, ow=9)
    for i in range(4):
        tx = 232 + i * 40
        outlined_circle(tx, 462 - abs(i - 1.5) * 7, 24, CAT, ow=7)
        ellipse(tx, 470 - abs(i - 1.5) * 7, 13, 10, PINK)
    ellipse(292, 424, 40, 26, PINK, rot=-0.28)


def megaphone():
    # drawn over the squashing paw: the clock shouts straight at the cat
    outlined_polygon([(462, 505), (590, 448), (606, 592), (478, 582)], TEAL, ow=8)
    outlined_ellipse(600, 520, 27, 74, (24, 120, 130), rot=0.05, ow=7)
    ellipse(600, 520, 15, 54, (16, 80, 95), rot=0.05)
    outlined_circle(484, 542, 23, CREAM, ow=6)
    thick_line(505, 584, 518, 628, 18, INK)
    # sound waves hitting the cat's cheek and bouncing off, ignored
    arc(648, 520, 40, -0.75, 0.75, 11, GOLD)
    arc(648, 520, 74, -0.66, 0.66, 11, GOLD)


def write_png(path):
    # box-downsample the supersampled buffer
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        row0 = (2 * y) * CW * 3
        row1 = (2 * y + 1) * CW * 3
        for x in range(W):
            i0 = row0 + 6 * x
            i1 = row1 + 6 * x
            for c in range(3):
                raw.append((buf[i0 + c] + buf[i0 + 3 + c] +
                            buf[i1 + c] + buf[i1 + 3 + c]) // 4)
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))
    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)


def main():
    background()
    bed()
    cat()
    clock()
    props()
    squashing_paw()
    megaphone()
    out = os.environ.get("ENTRY_OUT", "/output/entry.png")
    write_png(out)


if __name__ == "__main__":
    main()
