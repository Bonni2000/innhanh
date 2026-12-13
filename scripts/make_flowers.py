"""Vẽ hoa in chồng màu cho trang chủ: mỗi màu mực (C, M, Y, K) là một bản kẽm, tức một file SVG một màu.

Trang xếp bốn file lên nhau với mix-blend-mode: multiply, giống máy in thật: vàng chồng hồng ra đỏ,
xanh chồng vàng ra lá. Chạy lại: make flowers.
"""

import math
import random
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "backend/printing/static/site/img"
INK = {"c": "#00a3e0", "m": "#e6007e", "y": "#ffdd00", "k": "#1a1718"}
ANGLE = {"c": 15, "m": 75, "y": 0, "k": 45}  # góc tram của từng bản


class Plates:
    def __init__(self):
        self.parts = {ink: [] for ink in INK}

    def path(self, ink, d, tint=1.0):
        self.parts[ink].append(f'<path d="{d}"' + (f' opacity="{tint:.2f}"' if tint < 1 else "") + "/>")

    def knock_out(self, d):
        """Khoét trắng trên cả bốn bản, để lá và hoa nằm dưới không lẫn màu thành đen."""
        for parts in self.parts.values():
            parts.append(f'<path d="{d}" fill="#fff"/>')

    def line(self, d, width=1.4):
        self.parts["k"].append(f'<path d="{d}" fill="none" stroke="{INK["k"]}" stroke-width="{width:.1f}" stroke-linecap="round"/>')

    def dots(self, ink, dots):
        if dots:
            d = "".join(f"M{x - r:.1f} {y:.1f}a{r:.1f} {r:.1f} 0 1 0 {2 * r:.1f} 0a{r:.1f} {r:.1f} 0 1 0 {-2 * r:.1f} 0" for x, y, r in dots)
            self.parts[ink].append(f'<path d="{d}"/>')

    def save(self, name, width, height):
        for ink, parts in self.parts.items():
            (OUT / f"{name}-{ink}.svg").write_text(
                f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
                f'fill="{INK[ink]}">{"".join(parts)}</svg>', encoding="utf-8")


def place(x, y, angle, u, v):
    """Điểm (u dọc cánh, v ngang cánh) trong toạ độ trang."""
    a = math.radians(angle)
    return x + u * math.cos(a) - v * math.sin(a), y + u * math.sin(a) + v * math.cos(a)


def petal(x, y, angle, length, width, notch=0.0, start=0.0):
    """Cánh hoa: hẹp ở gốc, phình ở hai phần ba, đầu tròn hoặc hơi lõm."""
    def p(u, v):
        return "{:.1f} {:.1f}".format(*place(x, y, angle, u * length, v * width))
    return (f"M{p(start, 0)}C{p(.18, -.16)} {p(.38, -.56)} {p(.72, -.54)}"
            f"C{p(.94, -.52)} {p(1.04, -.2)} {p(1 - notch, 0)}"
            f"C{p(1.04, .2)} {p(.94, .52)} {p(.72, .54)}C{p(.38, .56)} {p(.18, .16)} {p(start, 0)}Z")


def halftone(x, y, angle, length, width, ink, step=7.5, reach=.8, biggest=.62):
    """Tram trong một cánh: chấm to ở gốc, nhỏ dần ra đầu cánh."""
    out, screen = [], math.radians(ANGLE[ink])
    size = int(length / step) + 2
    cos, sin = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    for i in range(-size, size + 1):
        for j in range(-size, size + 1):
            dx = step * (i * math.cos(screen) - j * math.sin(screen))
            dy = step * (i * math.sin(screen) + j * math.cos(screen))
            u, v = (dx * cos + dy * sin) / length, (-dx * sin + dy * cos) / width
            if not .06 < u < reach:
                continue
            half = .5 * math.sin(min(1, u / .74) * math.pi / 2) ** 1.25
            if abs(v) > half * .92:
                continue
            r = step * biggest * (1 - u / reach) ** .7
            if r > .55:
                out.append((x + dx, y + dy, r))
    return out


def veins(plates, x, y, angle, length, width, count=3):
    for i in range(count):
        v = (i - (count - 1) / 2) * .2
        a, b, c = place(x, y, angle, length * .16, v * width * .25), place(x, y, angle, length * .42, v * width), place(x, y, angle, length * (.68 - abs(v) * .5), v * width * 1.25)
        plates.line(f"M{a[0]:.1f} {a[1]:.1f}Q{b[0]:.1f} {b[1]:.1f} {c[0]:.1f} {c[1]:.1f}", 1.2)


def bloom(plates, rng, x, y, radius, kind, petals=8, turn=None):
    """Một bông: lớp ngoài, lớp trong lệch nửa cánh, tram ở gốc, gân và nhuỵ ở bản đen."""
    turn = rng.uniform(0, 360) if turn is None else turn
    outer, inner, shade = {"do": ("m", "y", "m"), "cam": ("y", "m", "m"), "xanh": ("c", "m", "m"), "tim": ("m", "c", "c"), "vang": ("y", "y", "m")}[kind]
    step = 360 / petals
    layer = [(turn + i * step + rng.uniform(-4, 4), radius * rng.uniform(.93, 1.05), radius * rng.uniform(.66, .78), rng.uniform(.02, .07)) for i in range(petals)]
    plates.knock_out("".join(petal(x, y, *shape) for shape in layer))
    for angle, length, width, notch in layer:
        plates.path(outer, petal(x, y, angle, length, width, notch), .95 if outer == "y" else .62)
        plates.dots(shade, halftone(x, y, angle, length, width, shade))
        veins(plates, x, y, angle, length, width)
    for i in range(petals):
        angle = turn + (i + .5) * step + rng.uniform(-5, 5)
        plates.path(inner, petal(x, y, angle, radius * rng.uniform(.6, .7), radius * .44, .03), {"y": .95, "m": .5, "c": .5}[inner])
    heart = radius * .15
    plates.path("y", f"M{x - heart:.1f} {y:.1f}a{heart:.1f} {heart:.1f} 0 1 0 {2 * heart:.1f} 0a{heart:.1f} {heart:.1f} 0 1 0 {-2 * heart:.1f} 0")
    seeds = []
    for i in range(34):
        r, a = heart * 1.25 * math.sqrt(i / 34), i * 2.39996
        seeds.append((x + r * math.cos(a), y + r * math.sin(a), 1.2 + radius / 120))
    plates.dots("k", seeds)
    for i in range(petals * 2):
        a = turn + i * step / 2 + rng.uniform(-6, 6)
        s, e = place(x, y, a, heart * 1.4, 0), place(x, y, a, heart * rng.uniform(2, 2.6), 0)
        plates.line(f"M{s[0]:.1f} {s[1]:.1f}L{e[0]:.1f} {e[1]:.1f}", 1.3)
        plates.dots("k", [(e[0], e[1], 2 + radius / 160)])


def leaf(plates, rng, x, y, angle, length):
    """Lá: xanh và vàng in chồng hơi lệch nhau, gân ở bản đen."""
    width = length * rng.uniform(.36, .44)

    def blade(shift):
        def p(u, v):
            px, py = place(x, y, angle, u * length, v * width)
            return f"{px + shift:.1f} {py + shift:.1f}"
        return f"M{p(0, 0)}C{p(.2, -.55)} {p(.62, -.62)} {p(1, 0)}C{p(.66, .5)} {p(.24, .58)} {p(0, 0)}Z"
    plates.knock_out(blade(0))
    plates.path("y", blade(0))
    plates.path("c", blade(length * .018), .62)
    plates.dots("c", halftone(x, y, angle, length, width * .9, "c", 7, .9, .5))
    tip = place(x, y, angle, length * .93, 0)
    plates.line(f"M{x:.1f} {y:.1f}L{tip[0]:.1f} {tip[1]:.1f}", 1.5)
    for i in range(1, 6):
        u = i * .15
        s = place(x, y, angle, length * u, 0)
        for side in (-1, 1):
            e = place(x, y, angle, length * (u + .13), side * width * .36 * math.sin(u * math.pi + .35))
            plates.line(f"M{s[0]:.1f} {s[1]:.1f}L{e[0]:.1f} {e[1]:.1f}", 1)


def sprig(plates, rng, x, y, angle, length, ink="m"):
    """Cành nụ nhỏ cho đỡ đặc."""
    bend = rng.uniform(-.25, .25)
    ctrl, end = place(x, y, angle, length * .55, length * bend), place(x, y, angle, length, 0)
    plates.line(f"M{x:.1f} {y:.1f}Q{ctrl[0]:.1f} {ctrl[1]:.1f} {end[0]:.1f} {end[1]:.1f}", 2)
    for i in range(7):
        t = .35 + i * .65 / 6
        bx = (1 - t) ** 2 * x + 2 * (1 - t) * t * ctrl[0] + t * t * end[0]
        by = (1 - t) ** 2 * y + 2 * (1 - t) * t * ctrl[1] + t * t * end[1]
        side = angle + (55 if i % 2 else -55) * (1 - t * .6)
        size = length * .15 * (1.25 - t * .5)
        plates.path(ink, petal(bx, by, side, size, size * .62), .95)
        plates.path("y", petal(bx, by, side + 8, size * .62, size * .4))


def garden():
    """Vòm hoa quanh tờ giấy ở đầu trang: khung 1000 × 1000, chừa giữa cho tờ giấy."""
    rng, plates = random.Random(30), Plates()
    for x, y, a, n in ((250, 190, 215, 210), (470, 110, 285, 190), (700, 130, 320, 220), (880, 330, 10, 170), (900, 560, 25, 180),
                       (850, 800, 60, 190), (640, 900, 100, 170), (380, 900, 120, 200), (170, 760, 160, 190), (120, 520, 185, 170),
                       (130, 330, 200, 170), (590, 120, 260, 170), (760, 880, 75, 170), (250, 860, 135, 190), (880, 210, 335, 170)):
        leaf(plates, rng, x, y, a, n)
    for x, y, a, n, ink in ((330, 130, 250, 190, "m"), (830, 160, 305, 200, "c"), (900, 690, 30, 150, "m"), (520, 910, 95, 130, "c"), (110, 640, 170, 160, "m"), (140, 230, 215, 170, "c")):
        sprig(plates, rng, x, y, a, n, ink)
    for x, y, r, kind, n in ((215, 245, 185, "do", 8), (765, 205, 200, "xanh", 9), (500, 130, 125, "cam", 7), (870, 470, 130, "cam", 8),
                             (820, 745, 195, "do", 8), (205, 790, 190, "tim", 9), (120, 510, 130, "vang", 8), (510, 880, 135, "vang", 8),
                             (355, 915, 80, "xanh", 6), (955, 610, 80, "tim", 6), (640, 60, 70, "do", 6), (70, 365, 75, "xanh", 6), (680, 925, 78, "cam", 6)):
        bloom(plates, rng, x, y, r, kind, n)
    plates.save("garden", 1000, 1000)


def single():
    """Một bông riêng: ô tiến trình in thêm từng màu."""
    rng, plates = random.Random(5), Plates()
    leaf(plates, rng, 150, 270, 35, 175)
    leaf(plates, rng, 250, 290, 150, 165)
    leaf(plates, rng, 230, 130, -60, 140)
    bloom(plates, rng, 200, 190, 150, "do", 8, 12)
    plates.save("bloom", 400, 400)


def border():
    """Dải hoa nằm ngang, dùng cho banner admin và chân trang."""
    rng, plates = random.Random(11), Plates()
    for i in range(9):
        leaf(plates, rng, 90 + i * 130, 250, -90 + rng.uniform(-55, 55), rng.uniform(130, 190))
    for i, ink in enumerate("mcmc"):
        sprig(plates, rng, 170 + i * 290, 260, -90 + rng.uniform(-25, 25), 200, ink)
    for i, (kind, r) in enumerate((("vang", 80), ("do", 125), ("xanh", 95), ("cam", 110), ("tim", 130), ("vang", 85), ("do", 110), ("xanh", 125))):
        bloom(plates, rng, 70 + i * 152, 265 - (i % 3) * 32, r, kind, 8)
    plates.save("border", 1200, 320)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    garden()
    single()
    border()
    for file in sorted(OUT.glob("*-?.svg")):
        print(file.name, f"{file.stat().st_size / 1024:.0f} KB")
