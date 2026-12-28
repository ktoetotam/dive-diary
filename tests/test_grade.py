import colorsys
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent / "skills" / "dive-diary"
SCRIPT = SKILL / "scripts" / "grade.py"
spec = importlib.util.spec_from_file_location("grade", SCRIPT)
gr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gr)


def stats(r, g, b, light=(.27, .39, .47, 1.75)):
    return {**{c: dict(zip(("p1", "p95", "p99", "mean"), v)) for c, v in zip("rgb", (r, g, b))},
            "light": dict(zip(("p2", "p50", "p98", "peak"), light))}


REEF = stats((.02, .69, .80, .24), (.05, .75, .87, .47), (.08, .91, .95, .63))
HAZE = stats((0, 0, 0, 0), (.32, .53, .55, .45), (.55, .85, .87, .76))


class TestOnRequestOnly(unittest.TestCase):
    def test_clip_pipeline_does_not_use_grading(self):
        self.assertNotIn("grade", (SKILL / "scripts" / "highlights.py").read_text(encoding="utf-8"))
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        before, section = text.split("## Colour Grading (Only on Request)\n")
        self.assertNotIn("grade.py", before)
        self.assertIn("only when the owner asks", section)
        self.assertIn("Do not run it, offer it", section)


class TestLooks(unittest.TestCase):
    def test_look_follows_the_recorded_red(self):
        self.assertEqual(gr.choose_look(REEF), "reef")
        self.assertEqual(gr.choose_look(HAZE), "blue")

    def test_colours_stay_in_range(self):
        steps = [i / 8 for i in range(9)]
        for s in (REEF, HAZE):
            for make in gr.LOOKS.values():
                look = make(s)
                for c in ((r, g, b) for r in steps for g in steps for b in steps):
                    self.assertTrue(all(0 <= v <= 1 for v in look(*c)), c)

    def test_reef_warms_coral_and_keeps_water_blue(self):
        look = gr.reef_look(REEF)
        coral, water = look(.35, .35, .38), look(.10, .45, .80)
        self.assertEqual(look(0, .40, .42)[0], 0)  # red is only strengthened, never made up
        self.assertGreater(coral[0], coral[2])
        self.assertGreater(water[2], water[1])
        self.assertGreater(water[1], water[0])

    def test_blue_cuts_haze_without_stretching_empty_water(self):
        look = gr.blue_look(HAZE)
        near, far = (0, .38, .65), (0, .53, .85)
        self.assertGreater(gr.luma(look(*far)) - gr.luma(look(*near)), 1.2 * (gr.luma(far) - gr.luma(near)))
        flat = gr.blue_look(stats((0, 0, 0, 0), (.45, .46, .46, .455), (.75, .76, .76, .755), (.376, .38, .384, 1.98)))
        self.assertLess(gr.luma(flat(0, .46, .76)) - gr.luma(flat(0, .45, .75)), 0.06)

    def test_blue_fits_the_clip_instead_of_glowing_or_going_black(self):
        look = gr.blue_look(stats((0, 0, 0, 0), (.2, .55, .57, .48), (.4, .95, .97, .85), (.24, .41, .48, 1.95)))
        sand, bright_sand, shark = (0, .53, .93), (0, .56, .97), (0, .25, .42)
        self.assertLess(max(look(*sand)), 1)
        self.assertGreater(gr.luma(look(*bright_sand)), gr.luma(look(*sand)) + 0.01)  # ripples stay visible
        self.assertGreater(gr.luma(look(*shark)), 0.8 * gr.luma(shark))

    def test_blue_never_reverses_light_and_dark(self):
        for light in ((.27, .39, .47, 1.75), (.24, .41, .48, 1.95), (.10, .35, .58, 1.5), (.02, .2, .9, 1.2), (.3, .3, .3, 2)):
            look = gr.blue_look(stats((0, 0, 0, 0), (0, 0, 0, 0), (0, 0, 0, 0), light))
            y = [gr.luma(look(0, i / 100, i / 60)) for i in range(61)]
            self.assertTrue(all(b >= a - 1e-9 for a, b in zip(y, y[1:])), light)

    def test_blue_keeps_every_recorded_hue(self):
        look = gr.blue_look(HAZE)
        for c in ((0, .38, .65), (0, .53, .85), (.05, .6, .3), (.4, .5, .6), (0, .8, 1)):
            before, after = colorsys.rgb_to_hsv(*c), colorsys.rgb_to_hsv(*look(*c))
            self.assertAlmostEqual(before[0], after[0], places=2)
            self.assertLessEqual(after[1], before[1] + 1e-6)


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
class TestCommand(unittest.TestCase):
    def tool(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True)

    def size(self, path):
        d = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,nb_frames:format_tags",
                                       "-of", "json", str(path)], capture_output=True, text=True, check=True).stdout)
        video = next(s for s in d["streams"] if s["codec_type"] == "video")
        return (video["width"], video["height"]), video.get("nb_frames"), len(d["streams"]), d["format"].get("tags", {})

    def test_grade_compare_and_still(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            raw = tmp / "DIVE 1.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=180x320:rate=30:duration=2", "-f", "lavfi", "-i",
                            "sine=duration=2", "-metadata", "location=+04.1755+073.5093/", "-pix_fmt", "yuv420p", str(raw)], check=True)
            before = raw.read_bytes()

            done = self.tool(raw, "--out", tmp / "g.mp4", "--compare", tmp / "ba.mp4")
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn("look: reef", done.stdout)
            size, frames, streams, tags = self.size(tmp / "g.mp4")
            self.assertEqual((size, frames, streams), ((180, 320), "60", 2))
            self.assertNotIn("location", tags)
            self.assertEqual(self.size(tmp / "ba.mp4")[0], (180, 160))

            self.assertEqual(self.tool(raw, "--still", "1", "--look", "blue", "--out", tmp / "s.png").returncode, 0)
            self.assertEqual(self.size(tmp / "s.png")[0], (360, 320))
            self.assertEqual(raw.read_bytes(), before)

            # Neither the original nor an earlier result is replaced by accident.
            graded = (tmp / "g.mp4").read_bytes()
            self.assertIn("already exists", self.tool(raw, "--out", tmp / "g.mp4").stderr)
            self.assertIn("is the original", self.tool(raw, "--out", raw, "--force").stderr)
            self.assertIn("outside the video", self.tool(raw, "--still", "9", "--out", tmp / "t.png").stderr)
            self.assertEqual((raw.read_bytes(), (tmp / "g.mp4").read_bytes()), (before, graded))


if __name__ == "__main__":
    unittest.main()
