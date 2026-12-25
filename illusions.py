"""Illusion scenes other than the rotating dot object.

Each scene is a factory: scene(plan, base) -> frame(t), where base is the 1080x915 background tile
and frame(t) returns the finished tile for second t of the 20 s Short. Every scene ends by showing
why it is an illusion, so whatever the narration claims is visible on screen.
Local luminance never flashes faster than about 1 Hz over a large area.
"""
from math import cos, pi, sin, tau

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

W, H = 1080, 915
CX, CY = 520, 450
S = 2  # supersampling
WHITE, GOLD, INK = (240, 244, 252), (255, 196, 92), (9, 13, 22)


def ramp(t, start, end):
    x = min(1, max(0, (t - start) / (end - start)))
    return x * x * (3 - 2 * x)


def mix(a, b, k):
    return tuple(round(x + (y - x) * k) for x, y in zip(a, b))


class Pen:
    """Antialiased drawing in tile coordinates. Colors may carry alpha 0..1."""

    def __init__(self, big):
        self.image = big.copy()
        self.draw = ImageDraw.Draw(self.image, "RGBA")

    @staticmethod
    def ink(color, alpha):
        return (*color, round(255 * min(1, max(0, alpha))))

    def poly(self, points, color, alpha=1):
        if alpha > .004:
            self.draw.polygon([(x * S, y * S) for x, y in points], fill=self.ink(color, alpha))

    def line(self, a, b, color, width=4, alpha=1, caps=True):
        if alpha <= .004:
            return
        self.draw.line([(a[0] * S, a[1] * S), (b[0] * S, b[1] * S)], fill=self.ink(color, alpha), width=round(width * S))
        if caps and alpha > .99:
            for x, y in (a, b):
                self.disc(x, y, width / 2, color)

    def disc(self, x, y, r, color, alpha=1):
        if alpha > .004:
            self.draw.ellipse([(x - r) * S, (y - r) * S, (x + r) * S, (y + r) * S], fill=self.ink(color, alpha))

    def ring(self, x, y, r, color, width=4, alpha=1):
        if alpha > .004:
            self.draw.ellipse([(x - r) * S, (y - r) * S, (x + r) * S, (y + r) * S],
                              outline=self.ink(color, alpha), width=round(width * S))

    def rect(self, x0, y0, x1, y1, color, alpha=1, radius=0):
        if alpha > .004:
            self.draw.rounded_rectangle([x0 * S, y0 * S, x1 * S, y1 * S], radius=radius * S, fill=self.ink(color, alpha))

    def cross(self, x, y, r, color, width=5):
        self.line((x - r, y), (x + r, y), color, width, caps=False)
        self.line((x, y - r), (x, y + r), color, width, caps=False)

    def done(self):
        return self.image.reduce(S)


def vector(draw):
    """Turn draw(pen, t, plan) into a scene factory."""
    def factory(plan, base):
        big = base.resize((W * S, H * S), Image.Resampling.BICUBIC)

        def frame(t):
            pen = Pen(big)
            draw(pen, t, plan)
            return pen.done()
        return frame
    return factory


def turned(points, angle, x=0, y=0):
    c, s = cos(angle), sin(angle)
    return [(x + a * c - b * s, y + a * s + b * c) for a, b in points]


def square(half):
    return [(-half, -half), (half, -half), (half, half), (-half, half)]


def panel_mask():
    """Rounded stage that leaves the headline and caption clear, as 0..1 with a colour axis."""
    mask = Image.new("L", (W * S, H * S))
    ImageDraw.Draw(mask).rounded_rectangle([110 * S, 26 * S, 930 * S, 884 * S], radius=30 * S, fill=255)
    return np.asarray(mask.reduce(S), np.float32)[..., None] / 255


def swing(t, period):
    """Constant-speed back and forth between -1 and 1, starting at -1."""
    return 1 - 4 * abs((t / period) % 1 - .5)


# ---------------------------------------------------------------- hidden object

def star(cx, cy, r, inner=.45):
    return [(cx + r * (1 if i % 2 == 0 else inner) * sin(i * pi / 5),
             cy - r * (1 if i % 2 == 0 else inner) * cos(i * pi / 5)) for i in range(10)]


def silhouette(name):
    """Mask in tile pixels, centred on CX, CY, roughly 460 px tall."""
    image = Image.new("L", (W, H))
    d = ImageDraw.Draw(image)
    x, y = CX, CY
    if name == "tree":
        for top, bottom, half in ((-225, -65, 105), (-135, 60, 150), (-35, 180, 200)):
            d.polygon([(x, y + top), (x + half, y + bottom), (x - half, y + bottom)], fill=255)
        d.rectangle([x - 38, y + 178, x + 38, y + 260], fill=255)
        d.polygon(star(x, y - 240, 62), fill=255)
    elif name == "fish":
        d.ellipse([x - 235, y - 120, x + 130, y + 120], fill=255)
        d.polygon([(x + 85, y), (x + 260, y - 145), (x + 215, y), (x + 260, y + 145)], fill=255)
        d.polygon([(x - 90, y - 95), (x + 20, y - 205), (x + 60, y - 70)], fill=255)
        d.polygon([(x - 60, y + 100), (x + 15, y + 185), (x + 45, y + 80)], fill=255)
        d.ellipse([x - 180, y - 62, x - 128, y - 10], fill=0)
    elif name == "key":
        d.ellipse([x - 270, y - 120, x - 30, y + 120], fill=255)
        d.ellipse([x - 205, y - 55, x - 95, y + 55], fill=0)
        d.rectangle([x - 45, y - 34, x + 270, y + 34], fill=255)
        d.rectangle([x + 125, y + 30, x + 175, y + 120], fill=255)
        d.rectangle([x + 218, y + 30, x + 270, y + 145], fill=255)
    else:
        raise ValueError(f"Unknown silhouette {name!r}.")
    return image


def hidden(plan, base):
    """Random dots; the figure exists only as dots that move together."""
    cell, cols, rows = 10, 84, 86
    left, top = CX - cols * cell // 2, 22
    rng = np.random.default_rng(plan["seed"])
    accent = np.array(plan["color"], float)

    def texture():
        lit = rng.random((rows, cols)) < .5
        shade = rng.uniform(.62, 1, (rows, cols))
        return lit * shade

    back, front = texture(), texture()
    small = silhouette(plan["variant"]).crop((left, top, left + cols * cell, top + rows * cell))
    mask = np.asarray(small.resize((cols, rows), Image.Resampling.BOX)) > 127
    ink = np.array([[max(0, min(1, 4.6 - np.hypot(i - 4.5, j - 4.5))) for i in range(cell)] for j in range(cell)])
    ground = np.asarray(base, np.float32)
    moves = ((.4, 2.2), (3.4, 5.6), (7.4, 10.2), (11.4, 14.4))  # everything stands still in between

    def offset(t):
        clock = sum(max(0, min(t, b) - a) for a, b in moves)
        return round(9 * sin(clock * 2.1))

    def frame(t):
        shift = offset(t)
        moved_mask, moved = np.roll(mask, shift, 1), np.roll(front, shift, 1)
        field = np.where(moved_mask, moved, back)
        reveal = ramp(t, 11.4, 12.4)
        white = np.array(WHITE, float) * (1 - .06) + accent * .06
        color = np.where(moved_mask[..., None], white + (np.array(GOLD) - white) * reveal,
                         white * (1 - .72 * reveal))
        dots = np.kron(field[..., None] * color, ink[..., None])
        out = ground.copy()
        region = out[top:top + rows * cell, left:left + cols * cell]
        alpha = np.kron(field, ink)[..., None].clip(0, 1)
        region[:] = region * (1 - alpha) + dots
        return Image.fromarray(out.clip(0, 255).astype(np.uint8))
    return frame


# ---------------------------------------------------------------- motion

@vector
def straight(pen, t, plan):
    """Tusi couple: eight dots on eight straight lines look like a rolling wheel."""
    radius, n = 345, 8
    solo = ramp(t, 4.4, 5.2) * (1 - ramp(t, 9.4, 10.2))
    lines = ramp(t, 9.6, 10.6)
    pen.ring(CX, CY, radius + 30, plan["color"], 5, .75)
    for k in range(n):
        angle = k * pi / n
        ux, uy = cos(angle), sin(angle)
        gold = k == 2
        alpha = max(lines * .8, solo if gold else 0)
        pen.line((CX - ux * radius, CY - uy * radius), (CX + ux * radius, CY + uy * radius),
                 GOLD if gold else plan["color"], 3, alpha * .75)
        reach = radius * cos(t * tau / 3.4 - angle)
        x, y = CX + ux * reach, CY + uy * reach
        pen.disc(x, y, 23, mix(WHITE, GOLD, max(solo, lines) if gold else 0), 1 if gold else 1 - .88 * solo)


@vector
def stepping(pen, t, plan):
    """Two bars glide together; stripes make them look like alternating steps."""
    stripes = 1 - ramp(t, 9.6, 10.8)
    width, x0, x1 = 26, 104, 936
    for i in range((x1 - x0) // width):
        color = (246, 247, 250) if i % 2 == 0 else (4, 5, 9)
        pen.rect(x0 + i * width, 120, x0 + (i + 1) * width, 780, color, stripes)
    x = CX + 285 * swing(t, 12)
    half = width * 2  # whole stripe periods keep both edges on the same contrast
    pen.rect(x - half, 268, x + half, 338, (250, 226, 40), radius=6)
    pen.rect(x - half, 562, x + half, 632, (22, 34, 150), radius=6)
    if stripes < 1:
        pen.rect(x - half, 562, x + half, 632, (92, 130, 255), 1 - stripes, radius=6)
        for edge in (x - half, x + half):
            pen.line((edge, 210), (edge, 690), GOLD, 3, 1 - stripes, caps=False)


@vector
def breathing(pen, t, plan):
    """A rigid rotating square seems to grow and shrink behind four blocks."""
    half, cover = 262, 1 - .82 * ramp(t, 9.6, 10.8)
    pen.poly(turned(square(half), t * tau / 7.2, CX, CY), mix(plan["color"], WHITE, .12))
    for sx in (-1, 1):
        for sy in (-1, 1):
            a, b = 62, 400
            x0, x1 = sorted((CX + sx * a, CX + sx * b))
            y0, y1 = sorted((CY + sy * a, CY + sy * b))
            pen.rect(x0, y0, x1, y1, (38, 48, 70), cover, radius=10)


@vector
def pencil(pen, t, plan):
    """Rubber pencil: a rigid rod that bobs and tilts looks bendy."""
    clock = t if t < 9.6 else 9.6 + sum((1 - ramp(9.6 + i / 60, 9.6, 10.6)) / 60 for i in range(int((t - 9.6) * 60)))
    phase = clock * tau * 2.3
    lift, tilt = 62 * sin(phase), .23 * sin(phase + 1.15)
    x, y = CX, CY + lift
    body = lambda pts: turned(pts, tilt, x, y)  # noqa: E731
    pen.poly(body([(-300, -24), (235, -24), (235, 24), (-300, 24)]), (250, 196, 60))
    pen.poly(body([(-300, -8), (235, -8), (235, 8), (-300, 8)]), (255, 219, 118))
    pen.poly(body([(235, -24), (318, 0), (235, 24)]), (238, 205, 160))
    pen.poly(body([(290, -8), (320, 0), (290, 8)]), (40, 42, 52))
    pen.poly(body([(-342, -24), (-300, -24), (-300, 24), (-342, 24)]), (176, 186, 204))
    pen.poly(body([(-388, -22), (-342, -24), (-342, 24), (-388, 22)]), (244, 128, 150))
    ruler = ramp(t, 10.6, 11.3)
    for side in (-1, 1):
        a, b = body([(-400, side * 38), (340, side * 38)])
        pen.line(a, b, plan["color"], 4, ruler)


def barber(plan, base):
    """The same stripes seem to change direction as the window changes shape."""
    yy, xx = np.mgrid[:H, :W].astype(np.float32)
    ground, accent = np.asarray(base, np.float32), np.array(plan["color"], float)

    def frame(t):
        wide = ramp(t, 4.2, 5.4) * (1 - ramp(t, 9.4, 10.6)) + ramp(t, 11.6, 12.6)
        half_x, half_y = 82 + 300 * wide, 382 - 300 * wide
        phase = ((xx + yy) / 2**.5 - t * 88) / 74 * tau
        wave = (1 + np.tanh(np.cos(phase) * 7)) / 2
        inside = np.maximum(abs(xx - CX) - half_x, abs(yy - CY) - half_y)
        alpha = np.clip(.5 - inside, 0, 1)[..., None]
        stripes = np.array(INK) + (accent * .25 + np.array(WHITE) * .75 - np.array(INK)) * wave[..., None]
        edge = np.clip(3 - abs(inside - 3), 0, 1)[..., None]
        out = ground * (1 - alpha) + stripes * alpha
        out = out * (1 - edge) + accent * edge
        return Image.fromarray(out.clip(0, 255).astype(np.uint8))
    return frame


@vector
def pinna(pen, t, plan):
    """Rings of tilted squares only grow and shrink, yet seem to rotate."""
    scale = 1 + .24 * sin(t * tau / 3.6)
    spokes = ramp(t, 10, 11)
    for ring, (radius, n, lean) in enumerate(((168, 20, 1), (232, 28, 1), (300, 28, -1), (366, 34, -1))):
        r = radius * scale * .92
        size = 13.5 * radius / 232 * scale ** .5
        for k in range(n):
            a = k * tau / n
            x, y = CX + r * cos(a), CY + r * sin(a)
            tint = ring == 1 and k % 7 == 0
            tilt = a + lean * .42
            u, v = (cos(tilt) * size, sin(tilt) * size), (-sin(tilt) * size, cos(tilt) * size)
            corner = [(x - u[0] - v[0], y - u[1] - v[1]), (x + u[0] - v[0], y + u[1] - v[1]),
                      (x + u[0] + v[0], y + u[1] + v[1]), (x - u[0] + v[0], y - u[1] + v[1])]
            for i in range(4):  # one bright and one dark pair of edges carries the direction
                pen.line(corner[i], corner[(i + 1) % 4], WHITE if i in (0, 1) else (92, 104, 132), 4.5, caps=False)
            if tint and spokes:
                pen.line((CX + 170 * cos(a), CY + 170 * sin(a)), (CX + 285 * cos(a), CY + 285 * sin(a)), GOLD, 3, spokes)
                pen.disc(x, y, 9, GOLD, spokes)
    pen.disc(CX, CY, 11, GOLD)


def drift(plan, base):
    """Double drift: a striped ball moves straight up and down but seems to slant."""
    yy, xx = np.mgrid[:H, :W].astype(np.float32)
    ground, x0, gray = np.asarray(base, np.float32), 700, panel_mask()

    def frame(t):
        slow = 1 - ramp(t, 9.7, 10.7)
        sweep = swing(t, 3.2)
        y0 = CY + 270 * sweep
        heading = 1 if (t / 3.2) % 1 < .5 else -1
        inner = (t / 1.6) % 1  # stripes drift sideways, reversing with the ball
        phase = heading * (inner - .5) * 1.6 * 4.2 * slow
        d2 = (xx - x0) ** 2 + (yy - y0) ** 2
        envelope = np.exp(-d2 / (2 * 38**2))
        gabor = 118 * np.cos(tau * ((xx - x0) / 40 - phase)) * envelope
        out = ground * (1 - gray) + 122 * gray + gabor[..., None]
        image = Image.fromarray(out.clip(0, 255).astype(np.uint8))
        pen = ImageDraw.Draw(image, "RGBA")
        pen.ellipse([172, CY - 11, 194, CY + 11], fill=(190, 34, 60, 255))
        shown = round(255 * ramp(t, 10, 11))
        if shown:
            for x in (x0 - 82, x0 + 82):
                pen.line([(x, CY - 340), (x, CY + 340)], fill=(255, 214, 90, shown), width=5)
        return image
    return frame


# ---------------------------------------------------------------- things that vanish or change

def lilac(plan, base):
    """Lilac chaser: a travelling gap leaves a green afterimage and the discs fade."""
    radius, n = 292, 12
    yy, xx = np.mgrid[:H, :W].astype(np.float32)
    ground = np.asarray(base, np.float32)
    panel = panel_mask()
    gray, pink = np.array((176, 176, 178.)), np.array((222, 140, 214.))
    plain = ground * (1 - panel) + gray * panel
    blobs = []
    for k in range(n):
        a = k * tau / n - pi / 2
        d2 = (xx - CX - radius * cos(a)) ** 2 + (yy - CY - radius * sin(a)) ** 2
        blobs.append(np.exp(-(d2 / (2 * 30**2)) ** 1.25)[..., None] * (pink - gray))
    full = plain + sum(blobs)
    frames = []
    for k in range(n):
        image = Image.fromarray((full - blobs[k]).clip(0, 255).astype(np.uint8))
        d = ImageDraw.Draw(image)
        d.line([(CX - 15, CY), (CX + 15, CY)], fill=(20, 20, 24), width=5)
        d.line([(CX, CY - 15), (CX, CY + 15)], fill=(20, 20, 24), width=5)
        frames.append(image)

    def frame(t):
        if t < 11:
            return frames[int(t * 10 + 1e-6) % n].copy()
        image = frames[(110 + int((t - 11) / .75)) % n].copy()  # slow enough to see an empty place
        k = (110 + int((t - 11) / .75)) % n
        a = k * tau / n - pi / 2
        x, y = CX + radius * cos(a), CY + radius * sin(a)
        ImageDraw.Draw(image).ellipse([x - 58, y - 58, x + 58, y + 58], outline=(60, 62, 74), width=4)
        return image
    return frame


@vector
def vanish(pen, t, plan):
    """Motion-induced blindness: steady yellow dots drop out of sight."""
    stop = ramp(t, 10, 11)
    angle, step = t * tau / 6, 92
    pen.rect(100, 30, 940, 870, (2, 3, 8), radius=24)
    for i in range(-3, 4):
        for j in range(-3, 4):
            if i == j == 0:
                continue
            x, y = turned([(i * step, j * step)], angle, CX, CY)[0]
            if abs(x - CX) > 395 or abs(y - CY) > 395:
                continue
            for a, b in (((-19, 0), (19, 0)), ((0, -19), (0, 19))):
                p, q = turned([a, b], angle, x, y)
                pen.line(p, q, (44, 84, 255), 6, 1 - stop, caps=False)
    pulse = .5 + .5 * cos(t * tau * .8)
    pen.disc(CX, CY, 10, mix((190, 255, 205), (70, 235, 120), pulse))
    for a in (-pi / 2, pi / 6, 5 * pi / 6):
        x, y = CX + 205 * cos(a), CY + 205 * sin(a)
        pen.disc(x, y, 11, (255, 226, 40))
        pen.ring(x, y, 34, WHITE, 3, stop * .8)


def silence(plan, base):
    """Dots keep changing colour; turning the ring hides the change."""
    rng = np.random.default_rng(plan["seed"])
    spots = []
    while len(spots) < 96:
        r, a = rng.uniform(150, 385), rng.uniform(0, tau)
        x, y = r * cos(a), r * sin(a)
        if all((x - u) ** 2 + (y - v) ** 2 > 50**2 for u, v, _ in spots):
            spots.append((x, y, rng.random()))
    big = base.resize((W * S, H * S), Image.Resampling.BICUBIC)
    step, turn, angles = 1 / 60, 0, []
    for i in range(20 * 60 + 2):
        angles.append(turn)
        now = i * step
        active = ramp(now, 4.4, 4.7) * (1 - ramp(now, 9.5, 9.7))
        turn += active * 2.5 * (1 if int((now - 4.4) / 1.7) % 2 == 0 else -1) * step

    def hue(h):
        return tuple(round(150 + 100 * cos(tau * (h - k / 3))) for k in range(3))

    def frame(t):
        pen = Pen(big)
        angle = angles[int(t * 60)]
        for x, y, h in spots:
            u, v = turned([(x, y)], angle, CX, CY)[0]
            pen.disc(u, v, 19, hue(h + t * .42))
        pen.disc(CX, CY, 10, WHITE)
        return pen.done()
    return frame


def spiral(plan, base):
    """Motion aftereffect: after the spiral a still ball of dots seems to swell."""
    yy, xx = np.mgrid[:H, :W].astype(np.float32)
    dx, dy = xx - CX, yy - CY
    rr, aa = np.hypot(dx, dy), np.arctan2(dy, dx)
    ground = np.asarray(base, np.float32)
    disc = np.clip(425 - rr, 0, 1)[..., None]
    rng = np.random.default_rng(plan["seed"])
    n = 5200
    z = rng.uniform(-1, 1, n)
    a = rng.uniform(0, tau, n)
    x, y = np.sqrt(1 - z**2) * np.cos(a), np.sqrt(1 - z**2) * np.sin(a)
    big = base.resize((W * S, H * S), Image.Resampling.BICUBIC)
    pen = Pen(big)
    for u, v in zip(x, y):
        pen.disc(CX + 300 * u, CY + 300 * v, rng.uniform(1.8, 3.6), mix(WHITE, plan["color"], rng.uniform(0, .6)),
                 rng.uniform(.5, 1))
    pen.disc(CX, CY, 11, GOLD)
    ball = pen.done()

    def frame(t):
        if t >= 11.5:
            return ball.copy()
        wave = np.cos(3 * aa + rr / 23 + t * tau * 1.05)  # arms run inward
        level = (1 + np.tanh(wave * 3.4)) / 2
        paint = np.array(INK) + (np.array(WHITE) - np.array(INK)) * level[..., None]
        out = ground * (1 - disc) + paint * disc
        image = Image.fromarray(out.clip(0, 255).astype(np.uint8))
        d = ImageDraw.Draw(image)
        d.ellipse([CX - 17, CY - 17, CX + 17, CY + 17], fill=INK)
        d.ellipse([CX - 11, CY - 11, CX + 11, CY + 11], fill=GOLD)
        return image
    return frame


def fruit(name):
    """Flat colour picture of a fruit plus its line drawing, on a light panel."""
    s = 2
    color = Image.new("RGB", (W * s, H * s), (214, 214, 214))
    d = ImageDraw.Draw(color)

    def e(x0, y0, x1, y1, fill):
        d.ellipse([v * s for v in (x0, y0, x1, y1)], fill=fill)

    def p(points, fill):
        d.polygon([(x * s, y * s) for x, y in points], fill=fill)
    x, y = CX, CY + 20
    if name == "strawberry":
        red, green = (226, 44, 56), (52, 158, 70)
        body = []
        for i in range(180):
            a = i * tau / 180
            r = 1 - .10 * cos(2 * a)
            body.append((x + 262 * r * cos(a) * (1 - .30 * max(0, sin(a)) ** 1.5), y + 40 + 285 * sin(a) * r))
        p(body, red)
        for k in range(7):  # leaves droop over the shoulders of the berry
            a = pi * (.06 + .88 * k / 6)
            tip = (x + 215 * cos(a), y - 218 + 128 * sin(a))
            nx, ny = -sin(a) * 30, cos(a) * 30
            mid = (x + 105 * cos(a), y - 218 + 66 * sin(a))
            p([(x, y - 236), (mid[0] - nx, mid[1] - ny), tip, (mid[0] + nx, mid[1] + ny)], green)
        e(x - 128, y - 256, x + 128, y - 176, green)
        p([(x - 14, y - 218), (x + 14, y - 218), (x + 30, y - 318), (x + 4, y - 322)], green)
        for row, (dy, count) in enumerate(((-70, 4), (5, 5), (80, 4), (155, 3), (225, 2))):
            for k in range(count):
                sx = x + (k - (count - 1) / 2) * 92
                e(sx - 8, y + dy - 13, sx + 8, y + dy + 13, (250, 214, 96))
    elif name == "tangerine":
        e(x - 290, y - 215, x + 290, y + 295, (246, 138, 26))
        leaf = [(k / 20, sin(k / 20 * pi) ** .8) for k in range(21)]
        p([(x + 8 + 215 * u - 20 * v, y - 205 - 95 * u - 46 * v) for u, v in leaf]
          + [(x + 8 + 215 * u + 20 * v, y - 205 - 95 * u + 46 * v) for u, v in reversed(leaf)], (50, 152, 72))
        p([(x - 16, y - 192), (x + 14, y - 192), (x + 24, y - 262), (x - 2, y - 268)], (96, 88, 40))
    else:
        raise ValueError(f"Unknown fruit {name!r}.")
    color = color.reduce(s)
    gray = color.convert("L")
    # Shape only: all fills share nearly one gray, so any colour seen comes from the eye.
    flat = Image.blend(gray, Image.new("L", gray.size, 200), .72).convert("RGB")
    return color, flat


def afterimage(plan, base):
    """Stare at reversed colours, then a gray picture takes on the true ones."""
    color, flat = fruit(plan["variant"])
    values = np.asarray(color, float)
    luma = values.mean(2, keepdims=True)
    opposite = (178 - (values - luma) * .92).clip(0, 255)
    mask = Image.new("L", (W, H))
    ImageDraw.Draw(mask).rounded_rectangle([110, 26, 930, 884], radius=30, fill=255)

    def panel(picture):
        image = base.copy()
        image.paste(picture, (0, 0), mask)
        d = ImageDraw.Draw(image)
        d.ellipse([CX - 13, CY - 13, CX + 13, CY + 13], fill=(255, 255, 255))
        d.ellipse([CX - 8, CY - 8, CX + 8, CY + 8], fill=(16, 16, 20))
        return image
    first, second = panel(Image.fromarray(opposite.astype(np.uint8))), panel(flat)

    def frame(t):
        if t >= 12:
            return second.copy()
        image = first.copy()
        d = ImageDraw.Draw(image)
        d.rounded_rectangle([110, 896, 930, 906], radius=5, fill=(40, 50, 70))
        d.rounded_rectangle([110, 896, 110 + max(12, 820 * t / 12), 906], radius=5, fill=GOLD)
        return image
    return frame


# ---------------------------------------------------------------- size, brightness, lines

def brightness(plan, base):
    """One gray disc seems to change shade as it crosses a gradient."""
    ground, gray = np.asarray(base, np.float32), 128
    xx = np.arange(W, dtype=float)[None, :, None]
    mask = Image.new("L", (W, H))
    ImageDraw.Draw(mask).rounded_rectangle([110, 130, 930, 770], radius=26, fill=255)
    alpha = np.asarray(mask, float)[..., None] / 255
    shade = 18 + 220 * np.clip((xx - 110) / 820, 0, 1)

    def frame(t):
        even = ramp(t, 9.8, 11)
        level = shade * (1 - even) + 62 * even
        out = ground * (1 - alpha) + np.broadcast_to(level, ground.shape) * alpha
        image = Image.fromarray(out.clip(0, 255).astype(np.uint8)).resize((W * S, H * S), Image.Resampling.BILINEAR)
        pen = Pen(image)
        for x in (205, 835):
            pen.disc(x, 640, 52, (gray,) * 3)
        pen.disc(CX - 315 * cos(t * tau / 5), 330, 70, (gray,) * 3)
        return pen.done()
    return frame


@vector
def ebbinghaus(pen, t, plan):
    """The middle disc never changes size; only its neighbours do."""
    k = .5 - .5 * cos(t * tau / 3.6)
    fade = 1 - ramp(t, 10, 11)
    x, y = CX, CY
    big, distance = 26 + 74 * k, 138 + 128 * k
    for i in range(6):
        a = i * tau / 6 + pi / 6
        pen.disc(x + distance * cos(a), y + distance * sin(a), big, plan["color"], fade)
    pen.disc(x, y, 68, (255, 142, 60))
    guide = ramp(t, 10, 11)
    for side in (-1, 1):
        pen.line((x - 300, y + side * 68), (x + 300, y + side * 68), WHITE, 3, guide, caps=False)


@vector
def arrows(pen, t, plan):
    """Müller-Lyer: turning the wings makes equal bars look unequal."""
    guide, half = ramp(t, 10, 11), 205
    for row, y in enumerate((190, 450, 710)):
        spread = cos(t * tau / 4.4 + row * pi) * .98  # -1 wings in, +1 wings out
        color = GOLD if row == 1 else WHITE
        pen.line((CX - half, y), (CX + half, y), color, 11)
        for side in (-1, 1):
            x = CX + side * half
            for up in (-1, 1):
                pen.line((x, y), (x + side * spread * 88, y + up * 88 * (1.42 - spread * spread) ** .5 * .86), color, 11)
    for side in (-1, 1):
        pen.line((CX + side * half, 60), (CX + side * half, 840), plan["color"], 4, guide, caps=False)


@vector
def zollner(pen, t, plan):
    """Parallel lines look tilted once short strokes cross them."""
    strokes = ramp(t, 2.6, 4.2) * (1 - ramp(t, 10, 11))
    angle = -.62
    along, across = (cos(angle), sin(angle)), (-sin(angle), cos(angle))
    for i in range(-3, 4):
        c = (CX + across[0] * i * 104, CY + across[1] * i * 104)
        reach = (400**2 - (i * 104) ** 2) ** .5
        ends = [(c[0] + s * along[0] * reach, c[1] + s * along[1] * reach) for s in (-1, 1)]
        pen.line(*ends, mix(WHITE, GOLD, ramp(t, 10, 11)), 9)
        lean = angle + (1 if i % 2 else -1) * .62
        if strokes > .01:
            u = (cos(lean) * 38 * strokes, sin(lean) * 38 * strokes)
            for k in range(-int(reach / 42), int(reach / 42) + 1):
                m = (c[0] + along[0] * k * 42, c[1] + along[1] * k * 42)
                pen.line((m[0] - u[0], m[1] - u[1]), (m[0] + u[0], m[1] + u[1]), WHITE, 7)


@vector
def cafe(pen, t, plan):
    """Café wall: sliding alternate rows bends perfectly level lines."""
    tile, x0, x1 = 92, 110, 930
    slide = 23 * ramp(t, 2.4, 4.4) * (1 - ramp(t, 10, 11.2))
    for row in range(9):
        y = 36 + row * tile
        shift = slide * (0, 1, 2, 1)[row % 4] * 1.0
        x, k = x0 - 2 * tile + shift, 0
        while x < x1:
            a, b = max(x0, x), min(x1, x + tile)
            if b > a:
                pen.rect(a, y, b, y + tile, (240, 242, 247) if k % 2 == 0 else (10, 12, 18))
            x, k = x + tile, k + 1
    level = ramp(t, 10, 11)
    for row in range(10):
        y = 36 + row * tile
        pen.line((x0, y), (x1, y), mix((128, 130, 136), GOLD, level), 5, caps=False)


@vector
def kanizsa(pen, t, plan):
    """Four notched discs draw a square that is not there."""
    lock = ramp(t, 2.4, 3.6) * (1 - ramp(t, 10, 11)) + ramp(t, 13, 14)
    gap, r = 215, 118
    pen.rect(110, 26, 930, 884, (30, 38, 58), radius=26)
    for i, (sx, sy) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
        x, y = CX + sx * gap, CY + sy * gap
        pen.disc(x, y, r, mix(plan["color"], WHITE, .25))
        facing = i * pi / 2 + (1 - lock) * (pi * (.75 + .5 * i))
        wedge = [(0, 0)] + [(1.05 * r * cos(a * pi / 2 / 24), 1.05 * r * sin(a * pi / 2 / 24)) for a in range(25)]
        pen.poly(turned(wedge, facing, x, y), (30, 38, 58))


def snakes(plan, base):
    """Still rings of stepped brightness seem to creep round."""
    steps = ((12, 14, 24), (40, 74, 190), (246, 247, 250), (244, 206, 58))
    big = base.resize((W * S, H * S), Image.Resampling.BICUBIC)
    pen = Pen(big)
    wheels = [(CX - 206, CY - 208, 1), (CX + 206, CY - 208, -1), (CX - 206, CY + 208, -1), (CX + 206, CY + 208, 1)]
    for wx, wy, way in wheels:
        outer = 200
        for ring in range(6):
            inner, n = outer * .77, 24
            for k in range(n):
                start = (k + .5 * (ring % 2)) * tau / n
                for width, offset, color in ((.32, 0, 0), (.22, .32, 1), (.26, .54, 2), (.20, .80, 3)):
                    a0, a1 = (start + way * v * tau / n for v in (offset, offset + width))
                    arc = [a0 + (a1 - a0) * j / 4 for j in range(5)]
                    pen.poly([(wx + outer * cos(a), wy + outer * sin(a)) for a in arc]
                             + [(wx + inner * cos(a), wy + inner * sin(a)) for a in reversed(arc)], steps[color])
            outer = inner
        pen.disc(wx, wy, outer, INK)
    still = pen.done()
    ruled = still.copy()
    d = ImageDraw.Draw(ruled, "RGBA")
    for wx, wy, _ in wheels:
        d.line([(wx, wy - 205), (wx, wy + 205)], fill=(255, 70, 90, 255), width=4)
        d.line([(wx - 205, wy), (wx + 205, wy)], fill=(255, 70, 90, 255), width=4)

    def frame(t):
        return Image.blend(still, ruled, ramp(t, 10, 10.8))
    return frame


@vector
def necker(pen, t, plan):
    """A wire cube flips between two readings; gold tint suggests each one."""
    a, o = 205, 118
    front = [(CX - o / 2 + x * a, CY + o / 2 + y * a) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    back = [(x + o, y - o) for x, y in front]
    first, second = ramp(t, 4.6, 5.4) * (1 - ramp(t, 8.6, 9.2)), ramp(t, 9.2, 10) * (1 - ramp(t, 13, 13.6))
    pen.poly(front, GOLD, .42 * first)
    pen.poly(back, GOLD, .42 * second)
    for face in (front, back):
        for i in range(4):
            pen.line(face[i], face[(i + 1) % 4], WHITE, 9)
    for p, q in zip(front, back):
        pen.line(p, q, WHITE, 9)


# ---------------------------------------------------------------- find it

@vector
def pinwheels(pen, t, plan):
    """Twenty pinwheels; one turns the other way."""
    odd, reveal = plan["odd"], ramp(t, 10.2, 11)
    for k in range(20):
        x, y = 178 + (k % 4) * 228, 100 + (k // 4) * 177
        way, start = (-1 if k == odd else 1), k * 2.399
        dim = 1 - .78 * reveal * (k != odd)
        for blade in range(4):
            # Mirror-symmetric blades, so the shape itself gives nothing away.
            shape = [(0, 0), (30, -24), (74, 0), (30, 24)]
            color = (plan["color"], WHITE)[blade % 2]
            pen.poly(turned(shape, start + way * t * 2.1 + blade * pi / 2, x, y), mix(INK, color, dim))
        pen.disc(x, y, 9, mix(INK, GOLD, dim))
        if k == odd:
            pen.ring(x, y, 92, GOLD, 7, reveal)
    left = 1 - min(1, max(0, (t - 2) / 8))
    if t < 10.4:
        pen.rect(110, 896, 930, 906, (40, 50, 70), radius=5)
        pen.rect(110, 896, 110 + max(10, 820 * left), 906, GOLD, radius=5)


@vector
def bouncers(pen, t, plan):
    """Twenty balls bounce in time; one is a beat late."""
    odd, reveal = plan["odd"], ramp(t, 10.2, 11)
    for k in range(20):
        x, y = 178 + (k % 4) * 228, 148 + (k // 4) * 172
        wait = .17 if k == odd else 0
        beat = ((t - wait) / .95) % 1
        height = 92 * 4 * beat * (1 - beat)
        dim = 1 - .75 * reveal * (k != odd)
        pen.rect(x - 58, y + 28, x + 58, y + 34, mix(INK, (96, 110, 140), dim), radius=3)
        pen.disc(x, y - height, 27, mix(INK, mix(plan["color"], WHITE, .35), dim))
        if k == odd:
            pen.ring(x, y - 32, 86, GOLD, 7, reveal)
    left = 1 - min(1, max(0, (t - 2) / 8))
    if t < 10.4:
        pen.rect(110, 896, 930, 906, (40, 50, 70), radius=5)
        pen.rect(110, 896, 110 + max(10, 820 * left), 906, GOLD, radius=5)


SCENES = {f.__name__: f for f in (hidden, barber, drift, lilac, silence, spiral, afterimage, brightness, snakes)}
SCENES.update(straight=straight, stepping=stepping, breathing=breathing, pencil=pencil, pinna=pinna, vanish=vanish,
              ebbinghaus=ebbinghaus, arrows=arrows, zollner=zollner, cafe=cafe, kanizsa=kanizsa, necker=necker,
              pinwheels=pinwheels, bouncers=bouncers)
