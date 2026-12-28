#!/usr/bin/env python3
"""Improve the colour and light of a dive video. Run only when the owner asks for it.

  grade.py VIDEO --out graded.mp4                    grade the whole clip
  grade.py VIDEO --out graded.mp4 --compare ba.mp4   also write a before/after video
  grade.py VIDEO --still 0:06 --out preview.png      quick before/after picture of one moment

This is a separate tool: highlights.py never calls it. The input is only read, and existing
files are not replaced unless --force is given. Needs ffmpeg/ffprobe and the Python standard library.
"""
import argparse
import math
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from highlights import color_filters, probe, run, seconds  # noqa: E402

GRID = 33
SAMPLES = 12
# Below this 95th-percentile red, the water has absorbed the red light and it cannot be recovered.
RED_LOST = 0.15
SOFTEN = 0.92  # colour strength of the blue look; brighter pictures look more saturated than they are
BT709 = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]
YUV = "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"


def clamp(x):
    return 0.0 if x < 0 else 1.0 if x > 1 else x


def mix(a, b, t):
    return a + (b - a) * t


def smooth(lo, hi, x):
    t = clamp((x - lo) / (hi - lo))
    return t * t * (3 - 2 * t)


def contrast(x, amount):
    return mix(x, smooth(0, 1, x), amount)


def luma(c):
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def saturate(c, amount):
    grey = luma(c)
    return [grey + (v - grey) * amount for v in c]


# ---------------------------------------------------------------- measure

def percentiles(raw):
    """Packed RGB bytes -> 1st/95th/99th percentile and mean of each channel, from 0 to 1."""
    out = {}
    for i, name in enumerate("rgb"):
        ch = sorted(raw[i::3])
        if not ch:
            raise SystemExit("could not read any frames")
        at = lambda p: ch[min(len(ch) - 1, int(len(ch) * p / 100))] / 255
        out[name] = {"p1": at(1), "p95": at(95), "p99": at(99), "mean": sum(ch) / len(ch) / 255}
    # Brightness of whole pixels, and how far the strongest channel (blue, in deep water) runs ahead of it.
    pixels = sorted((luma(c), max(c)) for c in zip(raw[0::3], raw[1::3], raw[2::3]))
    at = lambda p: pixels[min(len(pixels) - 1, int(len(pixels) * p / 100))][0] / 255
    bright = pixels[int(len(pixels) * 0.9):]
    out["light"] = {"p2": at(2), "p50": at(50), "p98": at(98),
                    "peak": sum(m for _, m in bright) / max(sum(y for y, _ in bright), 1)}
    return out


def measure(src, info):
    """Sample frames spread over the whole clip; seeking keeps this quick for long videos."""
    with tempfile.TemporaryDirectory() as tmp:
        raw = b""
        for i in range(SAMPLES):
            part = Path(tmp) / f"{i}.rgb"
            run(["ffmpeg", "-v", "error", "-y", "-ss", f"{info['duration'] * (i + 0.5) / SAMPLES:.3f}", "-i", src,
                 "-map", "0:v:0", "-frames:v", "1", "-vf",
                 ",".join(["scale=96:-2", *color_filters(info["transfer"]), "format=rgb24"]), "-f", "rawvideo", part])
            raw += part.read_bytes() if part.exists() else b""
    return percentiles(raw)


def choose_look(stats):
    return "blue" if stats["r"]["p95"] < RED_LOST else "reef"


# ---------------------------------------------------------------- looks

def reef_look(stats):
    """The camera still recorded red: warm the reef and animals, keep the water a deep clean blue."""
    r, g, b = (stats[c]["mean"] for c in "rgb")
    # Shallow close-ups can be green all over; pull those part of the way back to neutral.
    green = clamp((g - b) / max(g, 0.01) * 2)
    fix_r = mix(1, min(1.35, (g / max(r, 0.01)) ** 0.5), green)
    fix_b = mix(1, min(1.35, (g / max(b, 0.01)) ** 0.7), green)

    def look(r, g, b):
        r, b = clamp(r * fix_r), clamp(b * fix_b)
        water = smooth(0.18, 0.48, b - r)
        bright = smooth(0.50, 0.90, luma((r, g, b)))  # keeps pale sand from blowing out
        lift = mix(0.86, 1.06, bright)
        reef = [r * mix(1.18, 1.03, bright), g, b * mix(0.92, 0.97, bright)]  # only strengthen recorded red
        reef = saturate([contrast(clamp(v) ** lift, 0.32) for v in reef], mix(1.30, 1.10, bright))
        sea = saturate([contrast(clamp(v), 0.30) for v in (r * 0.72, g * 1.02, b * 0.97)], 1.05)
        return [clamp(mix(x, y, water)) for x, y in zip(reef, sea)]
    return look


def blue_look(stats):
    """Red is gone: cut the haze with light and contrast only. Every pixel keeps the hue the camera recorded.

    The curve is fitted to each clip. Sunlit sand and water often have blue close to the screen's limit already;
    pushing them further turns them into a flat pale glow, so their room is measured first. Dark animals get
    more contrast too, but are not allowed to sink into black.
    """
    lo, mid, hi, peak = (stats["light"][k] for k in ("p2", "p50", "p98", "peak"))
    limit = 0.97 / max(1 + (peak - 1) * SOFTEN, 1)  # brightness at which the strongest channel is full
    ceiling = max(min(hi + 0.10, limit), mid + 0.01)
    centre = min(mix(mid, 0.44, 0.35), mid + 0.05) if mid < 0.44 else mid
    # Leave the brighter half enough room to keep its texture, even if the middle then stays where it was.
    centre = max(min(centre, ceiling - 1.15 * (hi - mid)), mid * 0.97)
    up = max(min(1.65, (ceiling - centre) / max(hi - mid, 0.01)), 0.5)
    floor = lo * 0.88
    down = max(min(1.45, (centre - floor) / max(mid - lo, 0.01)), 1.0)

    def curve(x):
        d = x - mid
        # Blend the two slopes around the middle so no edge shows in a smooth water gradient.
        t = smooth(-0.06, 0.06, d)
        y = centre + d * mix(down, up, t)
        knee = ceiling - 0.05
        if y > knee:
            y = knee + (1 - knee) * (1 - math.exp(-(y - knee) / (1 - knee)))
        return max(y, x * 0.85)  # dark animals and divers keep their detail instead of sinking into black

    def look(r, g, b):
        before = luma((r, g, b))
        if before <= 0:
            return [0.0, 0.0, 0.0]
        out = saturate([v * curve(before) / before for v in (r, g, b)], SOFTEN)
        top = max(out)
        if top > 1:  # does not fit the screen: pale it towards grey, which keeps its hue
            grey = min(luma(out), 1)
            out = [grey + (v - grey) * (1 - grey) / (top - grey) for v in out] if top > grey else [1.0] * 3
        return [clamp(v) for v in out]
    return look


LOOKS = {"reef": reef_look, "blue": blue_look}


def write_lut(path, look, strength):
    steps = [i / (GRID - 1) for i in range(GRID)]
    rows = [f"LUT_3D_SIZE {GRID}"]
    for b in steps:
        for g in steps:
            for r in steps:
                rows.append("%.5f %.5f %.5f" % tuple(mix(x, y, strength) for x, y in zip((r, g, b), look(r, g, b))))
    path.write_text("\n".join(rows) + "\n", encoding="ascii")


def grade_filters(name, lut):
    apply = ["format=gbrp16le", f"lut3d=file={lut}:interp=tetrahedral", "format=yuv444p10le"]
    if name == "reef":
        return ["hqdn3d=1:1:2:2", *apply, "unsharp=13:13:0.30:3:3:0", "unsharp=5:5:0.25:3:3:0"]
    # The strong stretch also lifts compression blocks and banding, so smooth those first. Keep the
    # temporal part of hqdn3d (the last two values) low: higher values smear the sand when the camera pans.
    return ["deblock=filter=weak:block=8:alpha=0.08:beta=0.04:gamma=0.04:delta=0.04", "hqdn3d=2:3:1:1",
            "format=yuv444p16le", "deband=1thr=0.004:2thr=0.004:3thr=0.004:range=14:blur=1",
            *apply, "unsharp=13:13:0.35:3:3:0"]


# ---------------------------------------------------------------- command

def check_outputs(src, outputs, force):
    seen = {src.resolve()}
    for p in outputs:
        if p.resolve() in seen:
            raise SystemExit(f"{p} is the original or is named twice; choose another name")
        seen.add(p.resolve())
        if p.exists() and not force:
            raise SystemExit(f"{p} already exists; choose another name or pass --force")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--out", required=True, help="graded .mp4, or a .png/.jpg with --still")
    ap.add_argument("--look", choices=["auto", *LOOKS], default="auto",
                    help="reef: red is still there; blue: deep or hazy footage without red (default: measure and choose)")
    ap.add_argument("--strength", type=float, default=1.0, help="0 (original) to 1 (full grade)")
    ap.add_argument("--compare", metavar="MP4", help="also write a before/after video without sound")
    ap.add_argument("--still", metavar="TIME", help="only write a before/after picture of this moment")
    ap.add_argument("--force", action="store_true", help="replace existing output files")
    a = ap.parse_args(argv)

    if not 0 <= a.strength <= 1:
        raise SystemExit("--strength must be between 0 and 1")
    src, out = Path(a.video), Path(a.out)
    if not src.is_file():
        raise SystemExit(f"not found: {src}")
    if a.still is not None and a.compare:
        raise SystemExit("--still already shows before and after; leave out --compare")
    if out.suffix.lower() not in ((".png", ".jpg", ".jpeg") if a.still is not None else (".mp4",)):
        raise SystemExit("--out must be a .png or .jpg with --still, and an .mp4 otherwise")
    compare = Path(a.compare) if a.compare else None
    check_outputs(src, [p for p in (out, compare) if p], a.force)

    info = probe(src)
    if a.still is not None and not 0 <= seconds(a.still) < info["duration"]:
        raise SystemExit(f"--still is outside the video ({info['duration']:.1f} s)")
    stats = measure(src, info)
    name = choose_look(stats) if a.look == "auto" else a.look
    print(f"look: {name} (red p95 {stats['r']['p95']:.2f})")
    if name == "blue" and stats["r"]["p95"] < RED_LOST:
        print("note: almost no red was recorded; reds cannot be recovered, so the picture stays blue but gets clearer")

    with tempfile.TemporaryDirectory() as tmp:
        lut = Path(tmp) / "grade.cube"
        write_lut(lut, LOOKS[name](stats), a.strength)
        lut_arg = re.sub(r"([\\':,\[\];])", r"\\\1", lut.as_posix())
        # At strength 0 the picture must stay the original, so the clean-up and sharpening go too.
        filters = grade_filters(name, lut_arg) if a.strength else ["null"]
        base = ",".join([*color_filters(info["transfer"])[:-1], "format=yuv420p10le"])  # 10 bits avoid banding
        graded = ",".join(filters)
        for p in (out, compare):
            if p:
                p.parent.mkdir(parents=True, exist_ok=True)

        # Side by side for upright video, stacked for wide video.
        both = (f"[0:v:0]{base},split[x][y];[y]{graded},{YUV}[g];[x]{YUV}[o];[o][g]")
        if a.still is not None:
            run(["ffmpeg", "-v", "error", "-y", "-ss", f"{seconds(a.still):.3f}", "-i", src, "-filter_complex",
                 both + stack(src), "-frames:v", "1", "-update", "1", out])
            print(out)
            return
        sound = ["-map", f"0:{info['audio']}", "-c:a", "aac", "-ac", "2", "-b:a", "160k"] if info["audio"] is not None else []
        x264 = ["-c:v", "libx264", "-preset", "medium", "-pix_fmt", "yuv420p", *BT709, "-movflags", "+faststart"]
        # -map_metadata -1 drops GPS position and device details, as for highlight clips.
        run(["ffmpeg", "-v", "error", "-y", "-i", src, "-map", "0:v:0", *sound, "-map_metadata", "-1",
             "-map_chapters", "-1", "-vf", f"{base},{graded},{YUV}", *x264, "-crf", "18", out])
        print(out)
        if compare:
            run(["ffmpeg", "-v", "error", "-y", "-i", src, "-an", "-map_metadata", "-1", "-map_chapters", "-1",
                 "-filter_complex", both + stack(src) + ",scale='trunc(iw/4)*2':'trunc(ih/4)*2'", *x264, "-crf", "21", compare])
            print(compare)


def stack(src):
    """ffmpeg turns phone video upright by itself, so ask it for the size of a decoded frame."""
    with tempfile.TemporaryDirectory() as tmp:
        frame = Path(tmp) / "f.ppm"
        run(["ffmpeg", "-v", "error", "-y", "-i", src, "-map", "0:v:0", "-frames:v", "1", frame])
        with open(frame, "rb") as f:
            f.readline()
            w, h = map(int, f.readline().split())
    return "hstack" if h > w else "vstack"


if __name__ == "__main__":
    main()
