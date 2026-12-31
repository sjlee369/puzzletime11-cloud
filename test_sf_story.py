"""Regression checks for the still-photo layout and dry-voice cue timing."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from shorts_factory import studio as st


class StoryTests(unittest.TestCase):
    def test_pause_end_and_spoken_numbers(self):
        ep = {"segments": [
            {"cues": [["첫 장면이에요", None, "01"]]},
            {"cues": [["11년 차입니다", "십일 년 차입니다", "02"],
                      ["마지막입니다", None, "03"]]},
        ]}
        audio = np.zeros(54000)
        for a, b in [(1500, 14000), (20600, 34300), (38000, 50600)]:
            audio[a:b] = .2
        cues = st.speech_timeline(ep, audio, 10000, 5.4)
        self.assertEqual(cues[0][0], 0)
        self.assertEqual(cues[1][2], "11년 차입니다")
        self.assertAlmostEqual(cues[1][0], 2.06, delta=.05)
        self.assertAlmostEqual(cues[2][0], 3.8, delta=.05)
        self.assertEqual(cues[-1][1], 5.4)

    def test_no_pause_and_empty_audio(self):
        ep = {"segments": [{"cues": [["한 문장", None, "01"], ["다음 말", None, "02"]]}]}
        cues = st.speech_timeline(ep, np.full(23000, .3), 10000, 2.3)
        self.assertGreaterEqual(min(b-a for a, b, *_ in cues), .8)
        with self.assertRaises(ValueError):
            st.speech_timeline(ep, np.zeros(23000), 10000, 2.3)

    def test_black_bands_and_no_motion(self):
        ep = {"title": ["자막이 바뀌어도", "같은 사진은 그대로"], "tag": "오늘의 이슈"}
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "images").mkdir()
            data = np.random.default_rng(42).integers(0, 255, (1024, 1536, 3), dtype=np.uint8)
            Image.fromarray(data).save(root / "images/01.jpg")
            screen = st.StillScreen(ep, root)
            cues = [(0, 1, "첫 문장", "01"), (1, 3, "다음 자막", "01")]
            a, b = [np.asarray(st.draw(screen, cues, st.shots(cues), t)) for t in (0, 2.9)]
            self.assertFalse(a[:50].any() or a[1500:].any())
            self.assertTrue(np.array_equal(a[478:1236], b[478:1236]))
            self.assertFalse(np.array_equal(a[1250:], b[1250:]))
            with self.assertRaises(ValueError):
                st.check_stills(root, cues)
            (root / "images/02.jpg").write_bytes((root / "images/01.jpg").read_bytes())
            with self.assertRaisesRegex(ValueError, "duplicate"):
                st.check_stills(root, [(i-1, i, "한 장", f"{i:02d}") for i in range(1, 13)])


if __name__ == "__main__":
    unittest.main()
