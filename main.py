"""Innocent cat: a serene cat beside a toppled fishbowl, the goldfish
safely relocated to a drinking glass, wet pawprints leading back to the cat.
Deterministic: no network, clock or randomness."""
import math
import os

from PIL import Image, ImageDraw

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


def s(v):
    return int(round(v * SS))


def box(x0, y0, x1, y1):
    return [s(x0), s(y0), s(x1), s(y1)]


def pts(seq):
    return [(s(x), s(y)) for x, y in seq]


def ellipse(d, b, fill, outline=INK, width=6):
    d.ellipse(box(*b), fill=fill, outline=outline, width=s(width) if outline else 0)


def bezier(p0, p1, p2, p3, t):
    u = 1 - t
    x = u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0]
    y = u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]
    return x, y


def thick_curve(d, ctrl, r0, r1, color, t0=0.0, t1=1.0, steps=160):
    for i in range(steps + 1):
        t = t0 + (t1 - t0) * i / steps
        x, y = bezier(*ctrl, t)
        r = r0 + (r1 - r0) * t
        d.ellipse(box(x - r, y - r, x + r, y + r), fill=color)


def pawprint(d, cx, cy, ang, scale, color):
    ca, sa = math.cos(ang), math.sin(ang)

    def rot(dx, dy):
        return cx + (dx * ca - dy * sa) * scale, cy + (dx * sa + dy * ca) * scale

    px, py = rot(0, 6)
    d.ellipse(box(px - 15 * scale, py - 12 * scale, px + 15 * scale, py + 12 * scale), fill=color)
    for dx, dy in ((-17, -12), (-6, -21), (6, -21), (17, -12)):
        tx, ty = rot(dx, dy)
        r = 6.5 * scale
        d.ellipse(box(tx - r, ty - r, tx + r, ty + r), fill=color)


def draw_background(d):
    d.rectangle(box(0, 0, SIZE, 700), fill=WALL)
    # subtle wallpaper stripes
    for x in range(0, SIZE, 64):
        d.rectangle(box(x, 0, x + 26, 680), fill=WALL_DARK)
    d.rectangle(box(0, 680, SIZE, 712), fill=BASE)
    d.rectangle(box(0, 712, SIZE, SIZE), fill=FLOOR)
    for y in (790, 880, 980):
        d.line(pts([(0, y), (SIZE, y)]), fill=FLOOR_DARK, width=s(4))


def draw_shadows(d):
    d.ellipse(box(120, 870, 470, 935), fill=FLOOR_DARK)
    d.ellipse(box(570, 880, 840, 930), fill=FLOOR_DARK)
    d.ellipse(box(830, 890, 975, 925), fill=FLOOR_DARK)


def draw_puddle_and_trail(d):
    # puddle spilling from the bowl's mouth toward the cat
    for b in ((515, 880, 660, 930), (560, 860, 640, 905), (600, 850, 660, 890)):
        d.ellipse(box(*b), fill=WATER)
    d.ellipse(box(545, 890, 600, 904), fill=WATER_LIGHT)
    # single wet pawprint trail from puddle back to the cat
    trail = [(492, 960, 1.0), (446, 992, 0.9), (404, 958, 0.8)]
    for i, (x, y, a) in enumerate(trail):
        col = tuple(int(c * a + f * (1 - a)) for c, f in zip(WATER, FLOOR))
        pawprint(d, x, y, -math.pi / 2 + (0.12 if i % 2 else -0.12), 0.9, col)


def draw_tail(d, part):
    ctrl = ((180, 850), (80, 900), (130, 985), (260, 965))
    ctrl2 = ((260, 965), (320, 958), (350, 945), (345, 912))
    if part == "outline":
        thick_curve(d, ctrl, 33, 30, INK)
        thick_curve(d, ctrl2, 30, 24, INK)
    else:
        thick_curve(d, ctrl, 27, 24, FUR, t0=0.05)
        thick_curve(d, ctrl2, 24, 18, FUR)
        # dark tip
        thick_curve(d, ctrl2, 21, 18, FUR_DARK, t0=0.72)


def draw_cat(d):
    # haunches and chest
    ellipse(d, (140, 600, 450, 920), FUR)
    ellipse(d, (190, 420, 410, 790), FUR)
    # haunch stripes, on the visible outer flanks
    for y in (700, 750, 800):
        d.line(pts([(152, y), (190, y + 12)]), fill=FUR_DARK, width=s(13))
        d.line(pts([(448, y), (410, y + 12)]), fill=FUR_DARK, width=s(13))
    # white bib
    ellipse(d, (248, 470, 352, 700), CREAM, outline=None)
    # front legs + neat paws together
    for x in (248, 302):
        d.rounded_rectangle(box(x, 640, x + 50, 885), radius=s(22), fill=CREAM, outline=INK, width=s(5))
    for x in (240, 300):
        ellipse(d, (x, 852, x + 60, 902), CREAM, width=5)
        for tx in (x + 20, x + 40):
            d.line(pts([(tx, 868), (tx, 900)]), fill=INK, width=s(3))
    # tiny wet drops on a paw (the only evidence on the cat)
    for x, y, r in ((300, 912, 6), (284, 924, 4.5)):
        d.ellipse(box(x - r, y - r * 1.3, x + r, y + r), fill=WATER)


def draw_head(d):
    # ears
    for sgn in (-1, 1):
        cx = 300
        outer = [(cx + sgn * 112, 330), (cx + sgn * 88, 198), (cx + sgn * 18, 262)]
        inner = [(cx + sgn * 96, 312), (cx + sgn * 84, 222), (cx + sgn * 40, 266)]
        d.polygon(pts(outer), fill=FUR, outline=INK, width=s(6))
        d.polygon(pts(inner), fill=PINK)
    ellipse(d, (180, 240, 420, 470), FUR)
    # forehead stripes
    for dx, h in ((-28, 52), (0, 62), (28, 52)):
        d.line(pts([(300 + dx, 250), (300 + dx * 0.8, 250 + h)]), fill=FUR_DARK, width=s(11))
    # cheek fluff and muzzle
    ellipse(d, (238, 378, 304, 440), CREAM, outline=None)
    ellipse(d, (296, 378, 362, 440), CREAM, outline=None)
    # half-lidded, utterly innocent eyes
    for cx in (248, 352):
        eb = (cx - 34, 330, cx + 34, 372)
        ellipse(d, eb, EYE, width=4)
        d.ellipse(box(cx - 6, 340, cx + 6, 372), fill=INK)
        # heavy upper lid, drooping serenely
        lid = [(cx - 40, 318), (cx + 40, 318), (cx + 40, 352), (cx - 40, 352)]
        d.polygon(pts(lid), fill=FUR)
        d.line(pts([(cx - 36, 352), (cx, 355), (cx + 36, 352)]), fill=INK, width=s(7), joint="curve")
        d.arc(box(cx - 34, 330, cx + 34, 372), 20, 160, fill=INK, width=s(4))
        # tiny lashes
        for dx in (-30, 30):
            d.line(pts([(cx + dx, 352), (cx + dx * 1.25, 345)]), fill=INK, width=s(4))
    # nose + smug little mouth
    d.polygon(pts([(286, 388), (314, 388), (300, 404)]), fill=PINK, outline=INK, width=s(3))
    d.line(pts([(300, 404), (300, 414)]), fill=INK, width=s(4))
    d.arc(box(276, 400, 302, 424), 10, 170, fill=INK, width=s(4))
    d.arc(box(298, 400, 324, 424), 10, 170, fill=INK, width=s(4))
    # whiskers
    for i, dy in enumerate((-8, 6, 20)):
        d.line(pts([(262, 404 + dy * 0.4), (148, 386 + dy * 1.6)]), fill=CREAM, width=s(4))
        d.line(pts([(338, 404 + dy * 0.4), (452, 386 + dy * 1.6)]), fill=CREAM, width=s(4))
    # halo
    d.ellipse(box(222, 150, 378, 196), outline=INK, width=s(16))
    d.ellipse(box(222, 150, 378, 196), outline=HALO, width=s(10))


def draw_bowl(base):
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    cx, cy, r = 712, 790, 118
    # glass body (translucent)
    d.ellipse(box(cx - r, cy - r, cx + r, cy + r), fill=GLASS_EDGE + (110,))
    # leftover water sloshed to the bottom
    d.chord(box(cx - r, cy - r, cx + r, cy + r), 25, 155, fill=WATER + (200,))
    # pebbles inside
    for i, (px, py, pr, col) in enumerate(((690, 885, 12, (238, 120, 150)), (716, 888, 11, (250, 205, 90)),
                                           (742, 882, 12, (130, 200, 120)), (666, 878, 10, (250, 205, 90)),
                                           (768, 872, 10, (238, 120, 150)))):
        d.ellipse(box(px - pr, py - pr * 0.8, px + pr, py + pr * 0.8), fill=col + (255,))
    base.alpha_composite(layer)
    d = ImageDraw.Draw(base)
    d.ellipse(box(cx - r, cy - r, cx + r, cy + r), outline=INK, width=s(6))
    # mouth of the bowl, facing the cat
    d.ellipse(box(586, 700, 632, 880), fill=(205, 236, 248), outline=INK, width=s(6))
    d.ellipse(box(598, 724, 620, 856), fill=WATER_LIGHT)
    # highlights
    d.arc(box(cx - r + 26, cy - r + 22, cx + r - 26, cy + r - 22), 250, 320, fill=(255, 255, 255), width=s(10))
    d.ellipse(box(cx + 44, cy - 84, cx + 62, cy - 66), fill=(255, 255, 255))


def draw_glass(base):
    poly = [(836, 590), (968, 590), (954, 908), (850, 908)]
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.polygon(pts(poly), fill=GLASS_EDGE + (120,))
    d.polygon(pts([(838, 650), (966, 650), (954, 908), (850, 908)]), fill=WATER + (170,))
    base.alpha_composite(layer)
    d = ImageDraw.Draw(base)
    # the rescued goldfish, alive and fine
    fx, fy = 900, 770
    d.polygon(pts([(fx + 26, fy), (fx + 58, fy - 26), (fx + 52, fy), (fx + 58, fy + 26)]), fill=FISH, outline=INK, width=s(4))
    d.ellipse(box(fx - 40, fy - 24, fx + 32, fy + 24), fill=FISH, outline=INK, width=s(5))
    d.polygon(pts([(fx - 4, fy - 22), (fx + 14, fy - 40), (fx + 18, fy - 20)]), fill=FISH, outline=INK, width=s(3))
    d.ellipse(box(fx - 26, fy - 10, fx - 12, fy + 4), fill=(255, 255, 255), outline=INK, width=s(2))
    d.ellipse(box(fx - 22, fy - 6, fx - 15, fy + 1), fill=INK)
    d.arc(box(fx - 40, fy - 2, fx - 24, fy + 12), 300, 60, fill=INK, width=s(3))
    for bx, by, br in ((872, 720, 8), (866, 690, 6), (874, 666, 4.5)):
        d.ellipse(box(bx - br, by - br, bx + br, by + br), outline=(255, 255, 255), width=s(3))
    # glass outline, rim and shine
    d.line(pts(poly + [poly[0]]), fill=INK, width=s(6), joint="curve")
    d.ellipse(box(836, 578, 968, 602), outline=INK, fill=(214, 240, 250), width=s(5))
    d.line(pts([(856, 620), (866, 880)]), fill=(255, 255, 255), width=s(8))


def main():
    out_dir = os.environ.get("ENTRY_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    img = Image.new("RGBA", (W, W), WALL + (255,))
    d = ImageDraw.Draw(img)
    draw_background(d)
    draw_shadows(d)
    draw_puddle_and_trail(d)
    draw_tail(d, "outline")
    draw_cat(d)
    draw_tail(d, "fill")
    draw_head(d)
    draw_bowl(img)
    draw_glass(img)
    final = img.convert("RGB").resize((SIZE, SIZE), Image.LANCZOS)
    final.save(os.path.join(out_dir, "entry.png"), optimize=True)


if __name__ == "__main__":
    main()
