"""Seeded microstructure for 250 mm UV tiles. Python 3.11 + NumPy.
Run with Blender 4.3's bundled python.exe. Row zero of each PNG is +V.
"""
from pathlib import Path
import struct
import zlib
import numpy as np

SIZE = 1024
MM = 250.0 / SIZE
TEXTURES = Path(__file__).resolve().parents[1] / 'Materials' / 'Textures'
SEEDS = {'pearl':73701, 'anodized':73709, 'nitrile':73727, 'brush':73741, 'satin':73751}


def encode(data):
    """RGB8 PNG. Delta rows keep the fine, near-white modulation compact."""
    def chunk(tag, body):
        return (struct.pack('>I', len(body)) + tag + body +
                struct.pack('>I', zlib.crc32(tag + body) & 0xffffffff))
    raw = np.empty((SIZE, 1 + 3 * SIZE), 'u1')
    raw[:, 0] = 1
    raw[:, 1:4] = data[:, 0]
    raw[:, 4:] = np.diff(data, axis=1).reshape(SIZE, -1)
    ihdr = struct.pack('>2I5B', SIZE, SIZE, 8, 2, 0, 0, 0)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr) +
            chunk(b'IDAT', zlib.compress(raw.tobytes(), 6)) + chunk(b'IEND', b''))


def normal(n):
    return (n - n.mean()) / max(n.std(), .0001)


def periodic(n, k, axis):
    """Smooth interpolation on a wrapped lattice, independently along U and V."""
    if k == SIZE:
        return n
    p = np.arange(SIZE, dtype='f') * (k / SIZE)
    a = p.astype('i')
    t = p - a.astype('f')
    t = (t*t*(3 - 2*t)).reshape((-1, 1) if axis == 0 else (1, -1))
    return n.take(a, axis=axis) * (1-t) + n.take((a+1) % k, axis=axis) * t


def grazes(rng, count, alignment):
    """Wrapped, finite hairlines. Soft shoulders avoid harsh mirror glints."""
    out = np.zeros((SIZE, SIZE), dtype='f')
    for _ in range(count):
        x, y = rng.uniform(0, SIZE, size=2)
        u = rng.normal(0, alignment) if alignment else rng.uniform(0, np.pi)
        half = rng.uniform(5, 52)
        width = rng.uniform(.42, 1.12)
        dx, dy = np.cos(u), np.sin(u)
        a, b = abs(half * dx) + 4, abs(half * dy) + 4
        x0 = np.arange(int(x-a), int(x+a)+1)
        y0 = np.arange(int(y-b), int(y+b)+1)
        xx, yy = x0[None, :] - x, y0[:, None] - y
        along = (xx * dx + yy * dy) / half
        across = (yy * dx - xx * dy) / width
        hit = np.exp(-across**2) * np.maximum(1 - along*along, 0)**2
        idx = np.ix_(y0 % SIZE, x0 % SIZE)
        out[idx] = np.maximum(out[idx], hit * rng.uniform(.35, 1))
    return out


def tile(stem):
    rng = np.random.default_rng(SEEDS[stem])
    def noise(x, y=None):
        y = x if y is None else y
        vals = rng.standard_normal((y, x), dtype='f')
        return normal(periodic(periodic(vals, y, 0), x, 1))
    clouds = .57 * noise(5) + .30 * noise(13) + .13 * noise(27)
    grain = noise(1024)
    fine = noise(624)
    peel = noise(176)
    pore = np.clip((noise(762) - 2.14) * .84, 0, 1)
    if stem == 'pearl':
        # Coated substrate. Pearl flakes lighten a small proportion of the finish.
        chip = np.clip((grain - 1.7) * .82, 0, 1)
        fleck = noise(820)
        cut = grazes(rng, 126, 0)
        luma = 249.9 + .96*clouds + .54*peel + .65*fleck + 4.7*chip - 4*pore - 9*cut
        cast = .58 * chip + .70 * fleck
        rough = .806 + .023*clouds + .039*peel + .026*fine + .015*grain - .115*chip + .14*cut
        height = 20.7*peel + 6.3*fine + 2.1*grain - 7*pore - 9*cut
    elif stem == 'anodized':
        # Shot-blasted joints and fine oxide grain.
        cut = grazes(rng, 106, 0)
        luma = 243 + 2.0*clouds + 1.9*peel + 2.65*grain + 2*fine - 8*pore + 13*cut
        cast = .8*grain
        rough = .835 + .020*clouds - .019*peel + .036*grain - .115*cut + .052*pore
        height = 15.2*fine + 16.5*grain - 18*pore - 12*cut
    elif stem == 'nitrile':
        # Mould texture; soft physical grain combined with shallow pits.
        rough_skin = noise(350)
        luma = 237.5 + 3.2*clouds + 2.6*rough_skin + 2.26*fine + 2.6*grain - 12*pore
        cast = .26*grain
        cut = 0.
        rough = .862 + .028*clouds + .03*rough_skin + .024*grain + .048*pore
        height = 22*rough_skin + 13.2*fine + 11.6*grain - 37*pore
    elif stem == 'brush':
        # Finite abrasive tracks, with a strong U bias at three different scales.
        track = noise(16, 933)
        bands = noise(5, 189)
        grit = noise(91, 1003)
        cut = grazes(rng, 445, .035)
        luma = 240 + 2*clouds + 2.1*bands + 4.7*track + 2.25*grit + 1.42*grain - 13*cut
        cast = .31 * track
        rough = .79 + .013*clouds + .033*bands - .061*track - .033*grit + .034*grain + .13*cut
        height = 31*track + 12*grit + 16*bands + 4*grain - 19*cut
    elif stem == 'satin':
        # Satin machine finish. More isotropic than the bare steel tool shank.
        track = noise(26, 1031)
        cut = grazes(rng, 228, .18)
        luma = 245.5 + 1.8*clouds + 2.12*track + 1.42*fine + 1.62*grain - 9*cut
        cast = .33*grain
        rough = .826 + .030*clouds - .028*track + .032*grain + .016*peel + .088*cut
        height = 11*track + 10.7*fine + 10.3*grain - 10*cut
    else:
        raise KeyError(stem)
    # Wrapped central difference. Image rows increase *down*, V increases up.
    sx = (np.roll(height, 1, 1) - np.roll(height, -1, 1)) / (2000 * MM)
    sy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) / (2000 * MM)
    inv = np.reciprocal(np.sqrt(1. + sx*sx + sy*sy))
    occ = np.clip(1 - .024*pore - .055*cut, 0, 1)
    # Metallic factor is wholly specified by the material. B remains 1.
    def rgb(r, g, b):
        return np.rint(np.clip(np.stack([r, g, b], axis=2), 0, 255)).astype('u1')
    return {
        'BaseColor': rgb(luma + cast, luma + .12*cast, luma - cast),
        'Normal': rgb(127.5 + sx*inv*127.5, 127.5 + sy*inv*127.5, 127.5 + inv*127.5),
        'ORM': rgb(255*occ, 255*rough, np.full_like(occ, 255)),
    }


def bake():
    TEXTURES.mkdir(parents=True, exist_ok=True)
    for stem in SEEDS:
        for role, data in tile(stem).items():
            path = TEXTURES / (stem + '_' + role + '.png')
            raw = encode(data)
            if not path.is_file() or raw != path.read_bytes():
                stage = path.with_suffix('.tmp')
                stage.write_bytes(raw)
                stage.replace(path)
            print(path.name, len(raw), data.mean(axis=(0, 1)).round(2), flush=True)


if __name__ == '__main__':
    bake()
