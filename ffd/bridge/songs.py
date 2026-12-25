"""Songs that no phone file has: a first draft of a phone arrangement, heard from Android's chiptune of the same piece.

**New work, not a recovered song.** The notes come from the audio, the split into parts and the instruments are choices
(:data:`PARTS`), and an ear should go over both. Four pieces are needed: 9, 10, 14 and 20. Song 15 has a name on both platforms and
no music on either; 43 and 45, which two lost chapters ask for, are reserved numbers without music as well.

How: the chiptunes are made of a few pulse and triangle waves tuned to A = 440 Hz. A non-negative fit of such waves (and of noise
bands for the drums) to the short-time spectrum gives a strength per semitone and moment; notes are what rises, holds and falls.
Then the beat is found, starts that lie near it are put on it, and the notes go to bass, melody, two inner parts and drums of an MFi
song with one loop. On song 31, which a phone
file has, 66 of 100 heard notes stand in the phone's score and 53 of 100 of its notes were heard (pitch class, 60 ms); the phone's own
arrangement differs from the chiptune, so the true figures are better. That is a sketch to work from, no more.

Needs numpy and either soundfile or ffmpeg; everything else in the package works without them.
"""
from __future__ import annotations

import io
import struct
import subprocess
from dataclasses import dataclass
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

NEEDED = (9, 10, 14, 20)
RATE, HOP, LOW, HIGH = 22050, 256, 28, 100
BEAT = 48                                                   # ticks; tempo command 0xC3
#: song -> title, instruments (General MIDI numbers) of melody, two inner parts and bass
PARTS = {9: ("踊り子フィーバー", (56, 61, 27, 33)), 10: ("刃の心", (77, 107, 107, 107)),
         14: ("エンディング１", (73, 48, 46, 32)), 20: ("異文化の里", (73, 24, 12, 32))}
#: (track, voice) of melody, inner parts, bass and drums. Voice 1 of the third track is the drum channel of MFi
PLACES = {"melody": (0, 0), "inner": (0, 1), "second": (0, 2), "bass": (0, 3), "drums": (2, 1)}
KICK, SNARE, HAT = 36, 38, 42


@dataclass
class Note:
    key: int
    start: float                                            # seconds, later ticks
    end: float
    strength: float


# ---------------------------------------------------------------- listening
def decode(b: bytes) -> Tuple["object", Optional[Tuple[float, float]]]:
    """(mono samples at 22,050 Hz, loop in seconds or None) of an ``mtxs`` file."""
    import numpy as np
    if b[:4] != b"mtxs":
        raise ValueError("no mtxs sound")
    length, start, end = struct.unpack_from("<3I", b, 4)
    return _samples(b[16:]), (start / 44100, end / 44100) if 0 <= start < end <= length else None


def _samples(ogg: bytes):
    """Ogg Vorbis as mono samples at ``RATE``: with ``soundfile`` where it is installed, else with ffmpeg."""
    import numpy as np
    try:
        import soundfile
    except (ImportError, OSError):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", "pipe:0", "-ac", "1", "-ar", str(RATE), "-f", "f32le", "pipe:1"], input=ogg, stdout=subprocess.PIPE, check=True).stdout
        return np.frombuffer(raw, "<f4")
    x, rate = soundfile.read(io.BytesIO(ogg), dtype="float32", always_2d=True)
    if rate != 2 * RATE:
        raise ValueError(f"{rate} samples a second, expected {2 * RATE}")
    n = np.arange(-32, 33)                                                                      # half the rate: low-pass, then every other sample
    low = np.sinc(n * 0.97 / 2) * np.kaiser(65, 9)
    mono = x.sum(1) * 0.5 ** 0.5 if x.shape[1] == 2 else x[:, 0]                                # as loud as ffmpeg mixes it
    return np.convolve(mono, low / low.sum(), "same")[::2].astype("<f4")


def _spectrum(x, size):
    """Short-time spectrum (Hann window, zeros around the sound), scaled as ``scipy.signal.stft`` does."""
    import numpy as np
    x = np.concatenate([np.zeros(size // 2), x, np.zeros(size // 2)])
    x = np.concatenate([x, np.zeros(-(len(x) - size) % HOP)])
    window = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(size) / size)
    frames = np.lib.stride_tricks.sliding_window_view(x, size)[::HOP]
    z = np.empty((size // 2 + 1, len(frames)), "f8")
    for i in range(0, len(frames), 256):
        z[:, i:i + 256] = np.abs(np.fft.rfft(frames[i:i + 256] * window, axis=1)).T / window.sum()
    return np.fft.rfftfreq(size, 1 / RATE), z


def _median5(a):
    """Median of five neighbours along the rows, zeros outside."""
    import numpy as np
    return np.median(np.lib.stride_tricks.sliding_window_view(np.pad(a, ((0, 0), (2, 2))), 5, axis=1), axis=-1)


def _waves(f):
    """Spectra of square, 25 % and 12.5 % pulse and triangle for every semitone."""
    import numpy as np
    k = np.arange(1, 41)
    odd = k % 2 == 1
    shapes = np.where(odd, 1 / k, 0), abs(np.sin(np.pi * k / 4)) / k, 1.3 * abs(np.sin(np.pi * k / 8)) / k, np.where(odd, 1 / k ** 2, 0)
    out = []
    for n in range(LOW, HIGH + 1):
        base = 440 * 2 ** ((n - 69) / 12)
        for shape in shapes:
            v = np.zeros(len(f))
            for h, a in zip(k, shape):
                if a > 1e-9 and base * h < f[-1]:
                    q = (f - base * h) / f[1]
                    near = abs(q) < 4
                    q = q[near]
                    with np.errstate(divide="ignore", invalid="ignore"):
                        lobe = np.where(abs(abs(q) - 1) < 1e-6, 0.5, np.sinc(q) / (1 - q ** 2))
                    v[near] = np.maximum(v[near], a * abs(lobe))
            v = v ** 0.6
            out.append(v / np.linalg.norm(v))
    return np.array(out).T


def listen(x):
    """(strength per semitone and moment, how far its base tone stands out, strength per noise band and moment)."""
    import numpy as np
    f, z = _spectrum(x, 4096)
    f, v = f[f < 6000], z[f < 6000] ** 0.6
    waves = _waves(f)
    octave = np.log2(np.maximum(f, 20))
    noise = np.array([np.exp(-0.5 * ((octave - np.log2(c)) / 0.45) ** 2) for c in np.geomspace(60, 5500, 12)]).T
    w = np.concatenate([waves, noise / np.linalg.norm(noise, axis=0)], 1)
    square, parts = w.T @ w, []
    for i in range(0, v.shape[1], 4000):
        project = w.T @ v[:, i:i + 4000]
        h = project + 1e-6
        for _ in range(100):
            h *= project / (square @ h + 0.05)
        parts.append(h)
    h = np.concatenate(parts, 1)
    n = waves.shape[1]
    strength = h[:n].reshape(-1, 4, h.shape[1]).sum(1)
    long_f, long_z = _spectrum(x, 8192)
    clear = np.zeros_like(strength)

    def at(hertz):
        b = int(round(hertz / long_f[1]))
        return long_z[max(0, b - 1):b + 2].max(0)
    for i in range(len(clear)):
        base = 440 * 2 ** ((i + LOW - 69) / 12)
        side = np.zeros(strength.shape[1])
        for step in (-1, 1):
            if base * abs(2 ** (step / 12) - 1) > 2.5 * long_f[1]:
                side = np.maximum(side, at(base * 2 ** (step / 12)))
        clear[i] = np.maximum(at(base) - side, 0)
    return strength, clear, h[n:]


def find_notes(strength, clear, on=0.08, ratio=0.15, rise=2.2, voices=6, shortest=6, one_below=52) -> List[Note]:
    import numpy as np
    q = _median5(strength.astype(float)) / np.percentile(strength.max(0), 95)
    q = np.where(clear > 0.016 * np.percentile(clear.max(0), 95), q, 0)
    m, low = q.copy(), one_below - LOW
    m[:low] = np.where(m[:low] >= m[:low].max(0) - 1e-9, m[:low], 0)                            # one bass note at a time
    order = -np.sort(-m, axis=0)
    m = np.where(m >= np.maximum(order[voices - 1], ratio * order[0]), m, 0)
    out, n = [], m.shape[1]
    for i in range(len(m)):
        p, whole, j = m[i], q[i], 0
        while j < n:
            if p[j] < on:
                j += 1
                continue
            a, peak, least, gap, again = j, whole[j], whole[j], 0, False
            while j < n:
                v = whole[j]
                gap = gap + 1 if p[j] < 0.35 * on or v < 0.15 * peak else 0
                if gap > 4:
                    break
                if j - a > 7:
                    least = min(least, v)
                    if v > rise * least and v - least > 0.12:
                        again = True
                        break
                else:
                    least = v
                peak, j = max(peak, v), j + 1
            if j - gap - a >= shortest:
                out.append(Note(i + LOW, a * HOP / RATE, (j - gap) * HOP / RATE, float(peak)))
            j += not again
    return sorted(out, key=lambda e: (e.start, e.key))


def find_drums(noise) -> List[Note]:
    """Sudden noise in all bands: low = kick, middle = snare, high alone = hat."""
    import numpy as np
    level = noise / (np.percentile(noise.sum(0), 95) + 1e-9)
    rise = np.maximum(level[:, 3:] - level[:, :-3], 0)
    total, out, last = rise.sum(0), [], -99
    for j in range(1, len(total) - 1):
        if total[j] > 0.45 and total[j] >= total[j - 1] and total[j] > total[j + 1] and j - last > 6:
            low, middle, high = rise[:4, j].sum(), rise[4:8, j].sum(), rise[8:, j].sum()
            key = KICK if low > middle and low > high else SNARE if middle + low > 0.8 * high else HAT
            out.append(Note(key, (j + 1) * HOP / RATE, (j + 6) * HOP / RATE, float(min(1, total[j]))))
            last = j
    return out


def find_beat(notes: Sequence[Note]) -> Tuple[float, float, float]:
    """(seconds per beat, where a beat falls, how well the starts lie on quarters of it: 1 = all)."""
    import numpy as np
    at, weight = np.array([n.start for n in notes]), np.array([n.strength for n in notes])
    best = (0.0, 0.5, 0.0)
    for bpm in np.arange(60, 180, 0.1):
        beat = 60 / bpm
        r = np.sum(weight * np.exp(2j * np.pi * at / (beat / 4))) / weight.sum()
        half = abs(np.sum(weight * np.exp(2j * np.pi * at / (beat / 2)))) / weight.sum()
        score = abs(r) + 0.3 * half
        if score > best[0] + 1e-9:
            best = score, beat, (np.angle(r) / (2 * np.pi) % 1) * beat / 4
            fit = abs(r)
    return best[1], best[2], float(fit)


# ---------------------------------------------------------------- arranging
def arrange(notes: Sequence[Note]) -> Dict[str, List[Note]]:
    """Bass: below C3 and lowest. Melody: the highest of the moment that is loud. The rest: two inner parts."""
    out: Dict[str, List[Note]] = {"melody": [], "inner": [], "second": [], "bass": []}
    for n in notes:
        beside = [m for m in notes if m.start < n.end - 2 and m.end > n.start + 2 and m is not n]
        if n.key < 48 or (n.key < 55 and all(m.key > n.key for m in beside)):
            out["bass"].append(n)
        elif all(m.key < n.key or m.strength < 0.5 * n.strength for m in beside) and n.key >= 57:
            out["melody"].append(n)
        else:
            held = [m for m in out["inner"] if m.end > n.start + 2]
            out["second" if len(held) >= 2 else "inner"].append(n)
    return out


def write_song(title: str, parts: Mapping[str, Sequence[Note]], instruments: Sequence[int], bpm: float, loop: Optional[Tuple[int, int]], end: int,
               date: str = "20261224") -> bytes:
    """An MFi song; note times in ticks (48 a beat)."""
    program = dict(zip(("melody", "inner", "second", "bass"), instruments))
    volume, side = {"melody": 58, "inner": 44, "second": 40, "bass": 54, "drums": 52}, {"melody": 32, "inner": 20, "second": 44, "bass": 32, "drums": 32}
    tracks = []
    for t in range(3):
        rows: List[Tuple[int, int, bytes]] = []                                                 # tick, order, bytes behind the wait
        if t == 0:
            rows += [(0, 0, b"\xff\xd0\x00"), (0, 0, b"\xff\xb0\x7f"), (0, 0, bytes((0xFF, 0xC3, max(1, min(255, round(bpm))))))]
            if loop:
                rows += [(loop[0], 2, b"\xff\xdd\x00"), (loop[1], 8, b"\xff\xdd\x01")]
            rows.append((end, 9, b"\xff\xd0\x01"))
        for part, (track, voice) in PLACES.items():
            if track != t or not parts.get(part):
                continue
            v = voice << 6
            number = program.get(part, 0)
            rows += [(0, 1, bytes((0xFF, 0xE2, v | volume[part]))), (0, 1, bytes((0xFF, 0xE3, v | side[part]))),
                     (0, 1, bytes((0xFF, 0xE1, v | (2 + (number > 63))))), (0, 1, bytes((0xFF, 0xE0, v | number & 63)))]
            for n in parts[part]:
                if part == "drums":
                    key, octave = n.key - 35, 0
                else:
                    octave = 0
                    key = n.key - 45
                    if key < 0:
                        octave, key = 3, key + 12
                    if key < 0:
                        octave, key = 2, key + 12
                    if key > 62:
                        octave, key = 1, key - 12
                if not 0 <= key < 63:
                    continue
                loud = max(16, min(63, round(26 + 37 * min(1.0, n.strength))))
                start, length = int(n.start), max(1, int(n.end) - int(n.start))
                while length > 0:                                                               # a note lasts at most 255 ticks
                    rows.append((start, 5, bytes((v | key, min(length, 255), loud << 2 | octave))))
                    start, length = start + 255, length - 255
        rows.sort(key=lambda r: r[:2])
        now, body = 0, bytearray()
        for tick, _order, b in rows + [(end, 10, b"\xff\xdf\x00")]:
            wait = tick - now
            if wait > 255:
                body += b"\0\xff\xdc" + bytes((wait >> 8,))                                     # 0xDC: 256 ticks each
                wait &= 255
            body += bytes((wait,)) + b
            now = tick
        tracks.append(bytes(body))
    head = b"\x01\x01" + bytes((len(tracks),))
    for tag, b in ((b"titl", title.encode("cp932", "replace")), (b"vers", b"0400"), (b"note", b"\0\1"), (b"exst", b"\0\1"), (b"sorc", b"\1"),
                   (b"supt", b"FFOracle draft"), (b"date", date.encode("ascii"))):
        head += tag + struct.pack(">H", len(b)) + b
    data = struct.pack(">H", len(head)) + head + b"".join(b"trac" + struct.pack(">I", len(b)) + b for b in tracks)
    return b"melo" + struct.pack(">I", len(data)) + data


def transcribe(b: bytes, number: int) -> Tuple[bytes, Dict[str, object]]:
    """(MFi song, what was found) from the chiptune ``sndc0_{number}.dat``."""
    title, instruments = PARTS.get(number, (f"song {number}", (80, 80, 80, 38)))
    x, loop = decode(b)
    strength, clear, noise = listen(x)
    notes, drums = find_notes(strength, clear), find_drums(noise)
    beat, phase, fit = find_beat(notes)
    first = min((n.start for n in notes), default=0.0)
    origin = phase + beat / 4 * ((first - phase) // (beat / 4))                                 # the quarter of a beat before the first note
    bpm = 60 / beat
    exact = round(bpm)                                                                          # the tempo command takes whole numbers: ticks follow it
    second = exact * BEAT / 60

    def tick(t: float) -> int:
        raw = max(0.0, (t - origin) / beat * BEAT)
        near = min((round(raw / g) * g for g in (12, 16)), key=lambda q: abs(q - raw))
        return round((near if fit > 0.5 and abs(near - raw) < 3 else raw) * (beat * second / BEAT))
    for n in notes + drums:
        n.start, n.end = tick(n.start), 0 if n.end is None else round(max(0.0, (n.end - origin) * second))
        n.end = max(n.end, n.start + 3)
    parts = arrange_ticks(notes)
    parts["drums"] = drums if len(drums) > 0.5 * len(x) / RATE else []
    end = max((n.end for p in parts.values() for n in p), default=0)
    span = None
    if loop and loop[1] - loop[0] > 5:
        span = round(max(0.0, loop[0] - origin) * second), round((loop[1] - origin) * second)
        end = max(end, span[1])
        for k in parts:
            parts[k] = [n for n in parts[k] if n.start < span[1]]
        end = span[1]
    return write_song(title, parts, instruments, exact, span, int(end)), {
        "notes": {k: len(v) for k, v in parts.items()}, "tempo": round(float(bpm), 2), "starts on the beat's quarters": round(fit, 2), "loop": span, "seconds": round(end / second, 1)}


def arrange_ticks(notes: Sequence[Note]) -> Dict[str, List[Note]]:
    return arrange([Note(n.key, n.start, n.end, n.strength) for n in sorted(notes, key=lambda e: (e.start, -e.key))])
