"""Innocent cat: a serene cat beside a toppled fishbowl, the goldfish
safely relocated to a drinking glass, wet pawprints leading back to the cat.
Pure standard library: own scanline rasterizer, 2x supersampling, own PNG
encoder. Deterministic: no network, clock or randomness."""
import math
import os
import struct
import zlib

SIZE = 1024
SS = 2  # supersampling factor
W = SIZE * SS

WALL = (38, 104, 122)
WALL_DARK = (30, 86, 102)
FLOOR = (242, 222, 178)
FLOOR_DARK = (222, 198, 150)
BASE = (250, 246, 236)
INK = (40, 28, 22)
FUR = (240, 138, 40)
FUR_DARK = (196, 96, 24)
CREAM = (255, 248, 232)
PINK = (244, 150, 160)
EYE = (186, 222, 70)
HALO = (255, 216, 74)
WATER = (78, 166, 221)
WATER_LIGHT = (160, 214, 245)
FISH = (255, 112, 30)
GLASS_EDGE = (220, 244, 252)
WHITE = (255, 255, 255)


class Canvas:
    """RGB pixel buffer at supersampled resolution; all public drawing
    methods take scene coordinates (0..SIZE) and scale them by SS."""

    def __init__(self, size, bg):
        self.n = size
        self.buf = bytearray(bytes(bg) * (size * size))

    # ---- low level, pixel space -------------------------------------
    def span(self, y, x0, x1, col, alpha=255):
        if y < 0 or y >= self.n:
            return
        a = max(0, math.ceil(x0 - 0.5))
        b = min(self.n, math.ceil(x1 - 0.5))
        if b <= a:
            return
        i = (y * self.n + a) * 3
        k = b - a
        if alpha >= 255:
            self.buf[i:i + 3 * k] = bytes(col) * k
        else:
            ia = 255 - alpha
            seg = self.buf[i:i + 3 * k]
            cc = bytes(col) * k
            self.buf[i:i + 3 * k] = bytes((v * ia + c * alpha + 127) // 255 for v, c in zip(seg, cc))

    def rows(self, y0, y1):
        return range(max(0, math.floor(y0)), min(self.n, math.ceil(y1) + 1))

    def _ellipse_px(self, cx, cy, rx, ry, col, alpha=255):
        if rx <= 0 or ry <= 0:
            return
        for y in self.rows(cy - ry, cy + ry):
            dy = (y + 0.5 - cy) / ry
            if -1 < dy < 1:
                hw = rx * math.sqrt(1 - dy * dy)
                self.span(y, cx - hw, cx + hw, col, alpha)

    def _ring_px(self, cx, cy, rx, ry, w, col):
        irx, iry = rx - w, ry - w
        for y in self.rows(cy - ry, cy + ry):
            yc = y + 0.5
            dy = (yc - cy) / ry
            if not -1 < dy < 1:
                continue
            ho = rx * math.sqrt(1 - dy * dy)
            di = (yc - cy) / iry if iry > 0 else 2
            if irx > 0 and -1 < di < 1:
                hi = irx * math.sqrt(1 - di * di)
                self.span(y, cx - ho, cx - hi, col)
                self.span(y, cx + hi, cx + ho, col)
            else:
                self.span(y, cx - ho, cx + ho, col)

    def _polygon_px(self, p, col, alpha=255):
        ys = [q[1] for q in p]
        m = len(p)
        for y in self.rows(min(ys), max(ys)):
            yc = y + 0.5
            xs = []
            for j in range(m):
                x1, y1 = p[j]
                x2, y2 = p[(j + 1) % m]
                if (y1 <= yc < y2) or (y2 <= yc < y1):
                    xs.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for j in range(0, len(xs) - 1, 2):
                self.span(y, xs[j], xs[j + 1], col, alpha)

    def _segment_px(self, a, b, w, col):
        (x1, y1), (x2, y2) = a, b
        r = w / 2
        dx, dy = x2 - x1, y2 - y1
        ln = math.hypot(dx, dy)
        if ln > 0:
            nx, ny = -dy / ln * r, dx / ln * r
            self._polygon_px([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny), (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], col)
        self._ellipse_px(x1, y1, r, r, col)
        self._ellipse_px(x2, y2, r, r, col)

    # ---- scene space ------------------------------------------------
    def rect(self, x0, y0, x1, y1, col):
        for y in self.rows(y0 * SS, y1 * SS):
            if y0 * SS <= y + 0.5 < y1 * SS:
                self.span(y, x0 * SS, x1 * SS, col)

    def ellipse(self, b, fill=None, outline=None, width=0, alpha=255):
        x0, y0, x1, y1 = (v * SS for v in b)
        cx, cy, rx, ry = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
        w = width * SS
        if fill is not None:
            if outline is not None and w > 0:
                self._ellipse_px(cx, cy, rx, ry, outline)
                self._ellipse_px(cx, cy, rx - w, ry - w, fill, alpha)
            else:
                self._ellipse_px(cx, cy, rx, ry, fill, alpha)
        elif outline is not None and w > 0:
            self._ring_px(cx, cy, rx, ry, w, outline)

    def circle(self, x, y, r, col):
        self._ellipse_px(x * SS, y * SS, r * SS, r * SS, col)

    def polygon(self, p, fill=None, outline=None, width=0, alpha=255):
        pp = [(x * SS, y * SS) for x, y in p]
        if fill is not None:
            self._polygon_px(pp, fill, alpha)
        if outline is not None and width > 0:
            self.line(list(p) + [p[0]], outline, width)

    def line(self, p, col, width):
        pp = [(x * SS, y * SS) for x, y in p]
        for j in range(len(pp) - 1):
            self._segment_px(pp[j], pp[j + 1], width * SS, col)

    def arc_points(self, b, a0, a1, inset=0.0):
        x0, y0, x1, y1 = b
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        rx, ry = (x1 - x0) / 2 - inset, (y1 - y0) / 2 - inset
        if a1 < a0:
            a1 += 360
        steps = max(8, int((a1 - a0) / 3))
        out = []
        for i in range(steps + 1):
            t = math.radians(a0 + (a1 - a0) * i / steps)
            out.append((cx + rx * math.cos(t), cy + ry * math.sin(t)))
        return out

    def arc(self, b, a0, a1, col, width):
        self.line(self.arc_points(b, a0, a1, width / 2), col, width)

    def chord(self, b, a0, a1, col, alpha=255):
        self.polygon(self.arc_points(b, a0, a1), fill=col, alpha=alpha)

    def rounded_rect(self, b, radius, fill, outline, width):
        def fillrr(x0, y0, x1, y1, r, col):
            X0, Y0, X1, Y1, R = x0 * SS, y0 * SS, x1 * SS, y1 * SS, r * SS
            for y in self.rows(Y0, Y1):
                yc = y + 0.5
                if not Y0 <= yc < Y1:
                    continue
                d = 0.0
                if yc < Y0 + R:
                    e = Y0 + R - yc
                    d = R - math.sqrt(max(0.0, R * R - e * e))
                elif yc > Y1 - R:
                    e = yc - (Y1 - R)
                    d = R - math.sqrt(max(0.0, R * R - e * e))
                self.span(y, X0 + d, X1 - d, col)

        x0, y0, x1, y1 = b
        fillrr(x0, y0, x1, y1, radius, outline)
        fillrr(x0 + width, y0 + width, x1 - width, y1 - width, max(0, radius - width), fill)

    # ---- output -----------------------------------------------------
    def downsample(self):
        """Box-filter SSxSS blocks into the final SIZE x SIZE RGB rows."""
        n, out = self.n, []
        stride = n * 3
        for oy in range(SIZE):
            r0 = self.buf[(2 * oy) * stride:(2 * oy + 1) * stride]
            r1 = self.buf[(2 * oy + 1) * stride:(2 * oy + 2) * stride]
            row = bytearray(SIZE * 3)
            for ch in range(3):
                a = r0[ch::6]
                b = r0[ch + 3::6]
                c = r1[ch::6]
                d = r1[ch + 3::6]
                row[ch::3] = bytes((p + q + u + v + 2) >> 2 for p, q, u, v in zip(a, b, c, d))
            out.append(bytes(row))
        return out


def write_png(path, rows, w, h):
    def chunk(tag, data):
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    raw = b"".join(b"\x00" + r for r in rows)  # filter type 0 per scanline
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw, 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)


def bezier(p0, p1, p2, p3, t):
    u = 1 - t
    x = u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0]
    y = u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]
    return x, y


def thick_curve(cv, ctrl, r0, r1, color, t0=0.0, t1=1.0, steps=160):
    for i in range(steps + 1):
        t = t0 + (t1 - t0) * i / steps
        x, y = bezier(*ctrl, t)
        cv.circle(x, y, r0 + (r1 - r0) * t, color)


def pawprint(cv, cx, cy, ang, scale, color):
    ca, sa = math.cos(ang), math.sin(ang)

    def rot(dx, dy):
        return cx + (dx * ca - dy * sa) * scale, cy + (dx * sa + dy * ca) * scale

    px, py = rot(0, 6)
    cv.ellipse((px - 15 * scale, py - 12 * scale, px + 15 * scale, py + 12 * scale), fill=color)
    for dx, dy in ((-17, -12), (-6, -21), (6, -21), (17, -12)):
        tx, ty = rot(dx, dy)
        cv.circle(tx, ty, 6.5 * scale, color)


def draw_background(cv):
    cv.rect(0, 0, SIZE, 700, WALL)
    for x in range(0, SIZE, 64):  # subtle wallpaper stripes
        cv.rect(x, 0, x + 26, 680, WALL_DARK)
    cv.rect(0, 680, SIZE, 712, BASE)
    cv.rect(0, 712, SIZE, SIZE, FLOOR)
    for y in (790, 880, 980):
        cv.rect(0, y - 2, SIZE, y + 2, FLOOR_DARK)


def draw_shadows(cv):
    cv.ellipse((120, 870, 470, 935), fill=FLOOR_DARK)
    cv.ellipse((570, 880, 840, 930), fill=FLOOR_DARK)
    cv.ellipse((830, 890, 975, 925), fill=FLOOR_DARK)


def draw_puddle_and_trail(cv):
    # puddle spilling from the bowl's mouth toward the cat
    for b in ((515, 880, 660, 930), (560, 860, 640, 905), (600, 850, 660, 890)):
        cv.ellipse(b, fill=WATER)
    cv.ellipse((545, 890, 600, 904), fill=WATER_LIGHT)
    # single wet pawprint trail from puddle back to the cat, drying as it goes
    trail = [(492, 960, 1.0), (446, 992, 0.9), (404, 958, 0.8)]
    for i, (x, y, a) in enumerate(trail):
        col = tuple(int(c * a + f * (1 - a)) for c, f in zip(WATER, FLOOR))
        pawprint(cv, x, y, -math.pi / 2 + (0.12 if i % 2 else -0.12), 0.9, col)


def draw_tail(cv, part):
    ctrl = ((180, 850), (80, 900), (130, 985), (260, 965))
    ctrl2 = ((260, 965), (320, 958), (350, 945), (345, 912))
    if part == "outline":
        thick_curve(cv, ctrl, 33, 30, INK)
        thick_curve(cv, ctrl2, 30, 24, INK)
    else:
        thick_curve(cv, ctrl, 27, 24, FUR, t0=0.05)
        thick_curve(cv, ctrl2, 24, 18, FUR)
        thick_curve(cv, ctrl2, 21, 18, FUR_DARK, t0=0.72)  # dark tip


def draw_cat(cv):
    # haunches and chest
    cv.ellipse((140, 600, 450, 920), fill=FUR, outline=INK, width=6)
    cv.ellipse((190, 420, 410, 790), fill=FUR, outline=INK, width=6)
    # haunch stripes, on the visible outer flanks
    for y in (700, 750, 800):
        cv.line([(152, y), (190, y + 12)], FUR_DARK, 13)
        cv.line([(448, y), (410, y + 12)], FUR_DARK, 13)
    # white bib
    cv.ellipse((248, 470, 352, 700), fill=CREAM)
    # front legs + neat paws together
    for x in (248, 302):
        cv.rounded_rect((x, 640, x + 50, 885), 22, CREAM, INK, 5)
    for x in (240, 300):
        cv.ellipse((x, 852, x + 60, 902), fill=CREAM, outline=INK, width=5)
        for tx in (x + 20, x + 40):
            cv.line([(tx, 868), (tx, 900)], INK, 3)
    # tiny wet drops on a paw (the only evidence on the cat)
    for x, y, r in ((300, 912, 6), (284, 924, 4.5)):
        cv.ellipse((x - r, y - r * 1.3, x + r, y + r), fill=WATER)


def draw_head(cv):
    for sgn in (-1, 1):  # ears
        cx = 300
        outer = [(cx + sgn * 112, 330), (cx + sgn * 88, 198), (cx + sgn * 18, 262)]
        inner = [(cx + sgn * 96, 312), (cx + sgn * 84, 222), (cx + sgn * 40, 266)]
        cv.polygon(outer, fill=FUR, outline=INK, width=6)
        cv.polygon(inner, fill=PINK)
    cv.ellipse((180, 240, 420, 470), fill=FUR, outline=INK, width=6)
    for dx, h in ((-28, 52), (0, 62), (28, 52)):  # forehead stripes
        cv.line([(300 + dx, 250), (300 + dx * 0.8, 250 + h)], FUR_DARK, 11)
    # cheek fluff and muzzle
    cv.ellipse((238, 378, 304, 440), fill=CREAM)
    cv.ellipse((296, 378, 362, 440), fill=CREAM)
    # half-lidded, utterly innocent eyes
    for cx in (248, 352):
        cv.ellipse((cx - 34, 330, cx + 34, 372), fill=EYE, outline=INK, width=4)
        cv.ellipse((cx - 6, 340, cx + 6, 372), fill=INK)
        # heavy upper lid, drooping serenely
        cv.polygon([(cx - 40, 318), (cx + 40, 318), (cx + 40, 352), (cx - 40, 352)], fill=FUR)
        cv.line([(cx - 36, 352), (cx, 355), (cx + 36, 352)], INK, 7)
        cv.arc((cx - 34, 330, cx + 34, 372), 20, 160, INK, 4)
        for dx in (-30, 30):  # tiny lashes
            cv.line([(cx + dx, 352), (cx + dx * 1.25, 345)], INK, 4)
    # nose + smug little mouth
    cv.polygon([(286, 388), (314, 388), (300, 404)], fill=PINK, outline=INK, width=3)
    cv.line([(300, 404), (300, 414)], INK, 4)
    cv.arc((276, 400, 302, 424), 10, 170, INK, 4)
    cv.arc((298, 400, 324, 424), 10, 170, INK, 4)
    for dy in (-8, 6, 20):  # whiskers
        cv.line([(262, 404 + dy * 0.4), (148, 386 + dy * 1.6)], CREAM, 4)
        cv.line([(338, 404 + dy * 0.4), (452, 386 + dy * 1.6)], CREAM, 4)
    # halo
    cv.ellipse((222, 150, 378, 196), outline=INK, width=16)
    cv.ellipse((222, 150, 378, 196), outline=HALO, width=10)


def draw_bowl(cv):
    cx, cy, r = 712, 790, 118
    b = (cx - r, cy - r, cx + r, cy + r)
    cv.ellipse(b, fill=GLASS_EDGE, alpha=110)  # translucent glass body
    cv.chord(b, 25, 155, WATER, alpha=200)  # leftover water at the bottom
    for px, py, pr, col in ((690, 885, 12, (238, 120, 150)), (716, 888, 11, (250, 205, 90)),
                            (742, 882, 12, (130, 200, 120)), (666, 878, 10, (250, 205, 90)),
                            (768, 872, 10, (238, 120, 150))):
        cv.ellipse((px - pr, py - pr * 0.8, px + pr, py + pr * 0.8), fill=col)
    cv.ellipse(b, outline=INK, width=6)
    # mouth of the bowl, facing the cat
    cv.ellipse((586, 700, 632, 880), fill=(205, 236, 248), outline=INK, width=6)
    cv.ellipse((598, 724, 620, 856), fill=WATER_LIGHT)
    # highlights
    cv.arc((cx - r + 26, cy - r + 22, cx + r - 26, cy + r - 22), 250, 320, WHITE, 10)
    cv.ellipse((cx + 44, cy - 84, cx + 62, cy - 66), fill=WHITE)


def draw_glass(cv):
    poly = [(836, 590), (968, 590), (954, 908), (850, 908)]
    cv.polygon(poly, fill=GLASS_EDGE, alpha=120)
    cv.polygon([(838, 650), (966, 650), (954, 908), (850, 908)], fill=WATER, alpha=170)
    # the rescued goldfish, alive and fine
    fx, fy = 900, 770
    cv.polygon([(fx + 26, fy), (fx + 58, fy - 26), (fx + 52, fy), (fx + 58, fy + 26)], fill=FISH, outline=INK, width=4)
    cv.ellipse((fx - 40, fy - 24, fx + 32, fy + 24), fill=FISH, outline=INK, width=5)
    cv.polygon([(fx - 4, fy - 22), (fx + 14, fy - 40), (fx + 18, fy - 20)], fill=FISH, outline=INK, width=3)
    cv.ellipse((fx - 26, fy - 10, fx - 12, fy + 4), fill=WHITE, outline=INK, width=2)
    cv.ellipse((fx - 22, fy - 6, fx - 15, fy + 1), fill=INK)
    cv.arc((fx - 40, fy - 2, fx - 24, fy + 12), 300, 60, INK, 3)
    for bx, by, br in ((872, 720, 8), (866, 690, 6), (874, 666, 4.5)):
        cv.ellipse((bx - br, by - br, bx + br, by + br), outline=WHITE, width=3)
    # glass outline, rim and shine
    cv.line(poly + [poly[0]], INK, 6)
    cv.ellipse((836, 578, 968, 602), fill=(214, 240, 250), outline=INK, width=5)
    cv.line([(856, 620), (866, 880)], WHITE, 8)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or os.environ.get("ENTRY_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    cv = Canvas(W, WALL)
    draw_background(cv)
    draw_shadows(cv)
    draw_puddle_and_trail(cv)
    draw_tail(cv, "outline")
    draw_cat(cv)
    draw_tail(cv, "fill")
    draw_head(cv)
    draw_bowl(cv)
    draw_glass(cv)
    write_png(os.path.join(out_dir, "entry.png"), cv.downsample(), SIZE, SIZE)


if __name__ == "__main__":
    main()
