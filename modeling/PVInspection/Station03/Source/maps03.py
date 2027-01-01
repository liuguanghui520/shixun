"""Bake the six Station03 one-metre UV repeats using NumPy, SciPy and Pillow.

Every map is a multiplier. The corresponding glTF factors are in pbr03.py.
Sample texel centres on a torus to preserve the relief through both seams.
"""
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.spatial import cKDTree


DEST = Path(__file__).resolve().parents[1] / "Materials" / "Textures"
N = 1024
F = np.float32
TAU = F(2 * np.pi)
Y, X = np.indices((N, N), dtype=F) + F(.5)


def step(start, end, x):
    t = np.clip((x - start) / (end - start), 0, 1)
    return t * t * (3 - 2 * t)


def rgb(r, g, b):
    planes = np.broadcast_arrays(r, g, b)
    return np.clip(np.stack(planes, axis=-1) + .5, 0, 255).astype(np.uint8)


def normals(mm):
    # In a PNG increasing row number is -V. Tangent +Y therefore needs
    # the *positive* derivative along the stored rows.
    k = N / 2000.
    nx = (np.roll(mm, 1, axis=1) - np.roll(mm, -1, axis=1)) * k
    ny = (np.roll(mm, -1, axis=0) - np.roll(mm, 1, axis=0)) * k
    inv = 127.5 / np.sqrt(1. + nx * nx + ny * ny)
    return rgb(127.5 + nx * inv, 127.5 + ny * inv, 127.5 + inv)


class Patch:
    def __init__(self, seed):
        self.random = np.random.default_rng(seed)

    def noise(self, rows=N, columns=None, y=Y, x=X):
        """Smooth periodic noise, or uncorrelated grain at full resolution."""
        cols = rows if columns is None else columns
        source = self.random.standard_normal((rows, cols), dtype=F)
        if rows == cols == N and y is Y and x is X:
            return source
        return map_coordinates(source, (y * (rows / N), x * (cols / N)),
                               mode="grid-wrap", order=3, output=F)

    def specks(self, count, minimum, maximum):
        """Unevenly sized oval inclusions with a separate raised transition."""
        core, lip = np.zeros((2, N, N), dtype=F)
        for x, y, t, u, v, a in self.random.random((count, 6)):
            x, y = x * N, y * N
            r = minimum + (maximum - minimum) * t ** 3
            pad = int(r + 2)
            offsets = np.arange(-pad, pad + 1, dtype=np.int32)
            rows, cols = offsets + int(y), offsets + int(x)
            dx = cols + .5 - x
            dy = rows[:, None] + .5 - y
            c, s = np.cos(u * TAU), np.sin(u * TAU)
            d = np.hypot(c * dx + s * dy, (s * dx - c * dy) / (.64 + .36 * v))
            region = np.ix_(rows % N, cols % N)
            core[region] = np.maximum(core[region], (.44 + .56 * a) *
                                      step(r + .38, r - .82, d))
            lip[region] = np.maximum(lip[region], step(1., 0., np.abs(d - r - .2)))
        return core, lip


def coat():
    """Fine powder enamel. Peaks and valleys mainly change the specular lobe."""
    p = Patch(30391)
    spray = .75 * p.noise(10, 5) + .26 * p.noise(39, 14)
    # Band-limit the orange peel, leaving both tiny undulations and a few
    # wider dimples where the powder has levelled out over isolated grains.
    seed = p.noise()
    skin = 2.75 * (gaussian_filter(seed, .84, mode="wrap") -
                   gaussian_filter(seed, 2.75, mode="wrap"))
    orange = skin + .47 * p.noise(191) + .24 * p.noise(64)
    dimple, rim = p.specks(420, .88, 3.4)
    grain = p.noise()
    tone = 249 + 1.6 * spray + 1.12 * orange + .57 * grain - 3.5 * dimple
    orm = rgb(255 - 3.8 * dimple, 227 + 4.5 * spray + 6.3 * orange +
              2.3 * grain + 9 * dimple - 2 * rim, 255)
    relief = .064 * orange + .048 * spray + .012 * grain - .119 * dimple + .031 * rim
    return rgb(tone, tone, tone), orm, relief


def zinc():
    """Hot-dip patches with separate lattice orientations and matte zones."""
    p = Patch(30392)
    patina = step(-1.42, 1.46, p.noise(6) + .56 * p.noise(21))
    grain = p.noise()
    # Jitter the growth front before the periodic nearest-nucleus query.
    x = (X + 4.4 * p.noise(27) + .96 * p.noise(169) + .32 * grain) % N
    y = (Y + 4.4 * p.noise(27) + .96 * p.noise(169) + .32 * p.noise()) % N
    count = 3842
    nuclei = p.random.uniform(0, N, (count, 2)).astype(F)
    tree = cKDTree(nuclei, boxsize=N)
    cell = np.empty((N, N), dtype=np.int32)
    margin = np.empty_like(grain)
    for start in range(0, N, 64):
        s = slice(start, start + 64)
        distances, indices = tree.query(np.stack((x[s], y[s]), -1), k=2, workers=1)
        cell[s] = indices[:, :, 0]
        margin[s] = distances[:, :, 1] - distances[:, :, 0]
    dx = (x - nuclei[cell, 0] + N / 2) % N - N / 2
    dy = (y - nuclei[cell, 1] + N / 2) % N - N / 2
    shade, phase, tilt, age = p.random.uniform(-1., 1., (4, count)).astype(F)[:, cell]
    angle = np.arctan2(dy, dx) - phase * TAU
    rad = np.hypot(dx, dy)
    folded = (angle + TAU / 12) % (TAU / 6) - TAU / 12
    along, across = rad * np.cos(folded), rad * np.abs(np.sin(folded))
    spine = np.exp(-1.53 * across * across)
    rib = np.sin(1.64 * along + 1.07 * across + tilt + .24 * grain)
    vane = .49 * np.cos(3 * angle + tilt) + .38 * np.cos(2 * angle) + .44 * spine
    fade = step(0., 4.6, margin)
    active = 1. - .47 * patina
    crystal = active * (17.5 * shade + 7.2 * vane + 3.2 * rib)
    glint = gaussian_filter(crystal, .51, mode="wrap")
    tone = 239 + glint - 7 * patina + 1.16 * grain
    base = rgb(tone - age, tone, tone + 1.3 * age)
    rough = 183 + 49 * patina - .86 * glint + 4.4 * age + 2.5 * grain
    orm = rgb(251 + 4 * fade, rough, 250 - 27 * patina + .17 * glint)
    facets = .021 * rad * np.cos(angle) * fade + .094 * shade + .05 * vane
    relief = gaussian_filter(active * (facets + .017 * rib), .61, mode="wrap")
    return base, orm, relief + .016 * grain + .037 * p.noise(67, 12)


def metal():
    """Finishing pass along U with short overlapping abrasive tracks."""
    p = Patch(30393)
    grain = p.noise()
    brush = .81 * p.noise(970, 11) + .42 * p.noise(422, 54)
    ground = p.noise(94, 5) + .52 * p.noise(294, 8)
    marks = np.zeros_like(brush)
    # A narrow abrasive path fades at both ends. The Y offsets wrap for
    # marks crossing the top edge, while the signed X distance wraps along U.
    for center, row, span, width, power in p.random.random((545, 5)):
        u = (X[0] - center * N + .5 * N) % N - .5 * N
        reach = 16 + 230 * span ** 2
        offset = np.arange(-3, 4)
        v = (offset[:, None] + .5 - (row * N) % 1 - .36 * u / reach).astype(F)
        line = np.exp(-np.square(v / (.57 + .73 * width)))
        fade = step(reach, reach * .34, np.abs(u))
        marks[(int(row * N) + offset) % N] += line * fade * (2 * power - 1)
    polish = .64 * brush + .26 * ground + 1.1 * marks
    tone = 244 + 4.18 * polish + 1.24 * grain + .9 * ground
    orm = rgb(254 - np.abs(marks), 217 - 14.6 * polish + 4.1 * ground + 2.4 * grain,
              252 + 1.3 * brush - np.abs(ground))
    relief = .069 * brush + .024 * ground + .118 * marks + .012 * grain
    return rgb(tone, tone, tone), orm, relief


def concrete():
    """Light, recently stripped concrete with casting marks and pinholes."""
    p = Patch(30394)
    lime = .68 * p.noise(6) + .32 * p.noise(27) + .32 * p.noise(13, 56)
    paste = p.noise(53) + .61 * p.noise(147) + .29 * p.noise(278)
    grain = p.noise()
    pores, rim = p.specks(1280, .82, 5.87)
    fine = step(1.67, 3.1, p.noise(491) - .23 * paste)
    stone, edge = p.specks(5540, .73, 4.32)
    quartz = stone * np.tanh(p.noise(146))
    stream = p.noise(7, 87) + .63 * p.noise(10, 164)
    tone = (231 + 7.5 * lime + 4.7 * paste + 1.89 * stream + 3.2 * grain
            + 24 * quartz - 42 * pores + 7 * rim - 16 * fine - 2.9 * edge)
    base = rgb(tone + 1.8 * lime, tone, tone - 2.3 * lime - 1.5 * stone)
    orm = rgb(253 - 91 * pores - 14 * fine, 225 + 6 * paste +
              16 * pores + 1.6 * grain - 19 * stone, 255)
    relief = (.34 * lime + .159 * paste + .075 * grain + .12 * stream
              + .21 * stone - .061 * edge - 1.26 * pores + .11 * rim - .21 * fine)
    return base, orm, relief


def grille():
    """Staggered punched face over a light-trapping backing. Fully opaque."""
    p = Patch(30395)
    # The even row count joins the two staggered sublattices at the V seam.
    # 64 x 74 sites per metre. Both sublattices need a distance evaluation
    # near a row boundary, where a single rounded row gives the wrong rim.
    pitch, rise = N / 64, N / 74
    def distance(row):
        dx = (X - pitch * (.25 + .5 * row) + pitch / 2) % pitch - pitch / 2
        dy = (Y - rise * (.5 + row) + rise) % (2 * rise) - rise
        return np.hypot(dx, dy)
    r = np.minimum(distance(0), distance(1))
    throat = step(5.17, 3.81, r)
    core = step(4.7, 3.14, r)
    lip = step(1.26, 0., np.abs(r - 5.44))
    grain = p.noise()
    powder = 1.36 * grain + 1.53 * p.noise(253) + 1.69 * p.noise(29)
    tone = 239 + powder + 11 * lip - 104 * throat - 57 * core
    orm = rgb(255 - 154 * throat - 42 * core, 189 + 2 * powder - 27 * lip + 63 * throat,
              248 - 245 * throat)
    relief = .013 * powder + .18 * lip - 1.17 * throat - .22 * core
    return rgb(tone, tone, tone), orm, relief


def wood():
    """Satin timber along U. Irregular growth bands bend around small knots."""
    p = Patch(30396)
    # Warp fibres in a periodic field instead of cutting a square from a
    # larger wood pattern. Knot deflections vanish before their half-period.
    grain = p.noise()
    offset = 4.67 * p.noise(9, 3) + 2.92 * p.noise(22, 4) + .81 * p.noise(50, 7)
    knot = np.zeros_like(offset)
    for x, y, size in ((.26, .13, 13.), (.66, .39, 8.), (.89, .82, 15.)):
        dx = ((X / N - x + .5) % 1. - .5) * N / (size * 1.7)
        dy = ((Y / N - y + .5) % 1. - .5) * N / size
        r = np.hypot(dx, dy)
        offset -= size * .94 * dy * np.exp(-.185 * r * r)
        knot += step(1.24, .06, r) * (.66 + .27 * np.cos(r * 17 + .26 * grain))
    v = Y + offset
    growth = 139 * v / N + .26 * p.noise(58, 4, y=v) + .038 * grain
    late = np.exp(-4.2 * (1 - np.cos(TAU * growth)))
    streak = p.noise(670, 32, y=v)
    fibre = p.noise(296, 9, y=v) + .51 * streak
    pores = step(1.31, 2.74, streak - .14 * grain + .41 * late)
    wash = p.noise(60, 4, y=v)
    tone = (235 + 6.2 * wash + 4.52 * fibre + 1.61 * grain - 17.4 * late
            - 57 * knot - 16 * pores)
    base = rgb(tone + 4.7 * late, tone, tone - 7.2 * late - 2 * wash)
    orm = rgb(255 - 14 * pores - 7 * knot,
              215 + 4 * wash + 4 * streak - 11 * late + 24 * pores, 255)
    relief = .054 * wash + .038 * fibre + .084 * late - .128 * pores - .11 * knot
    return base, orm, relief


JOBS = {job.__name__: job for job in (coat, zinc, metal, concrete, grille, wood)}


def generate(dest=DEST, keys=None):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    for name in keys or JOBS:
        base, orm, relief = JOBS[name]()
        for role, data in (("BaseColor", base), ("ORM", orm), ("Normal", normals(relief))):
            path = dest / f"{name}_{role}.png"
            temp = path.with_suffix(".png.tmp")
            Image.fromarray(data).save(temp, format="PNG", compress_level=6)
            temp.replace(path)
            print(path.name, path.stat().st_size, flush=True)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEST)
    parser.add_argument("sets", nargs="*", help=" ".join(JOBS))
    args = parser.parse_args()
    generate(args.out, args.sets)
