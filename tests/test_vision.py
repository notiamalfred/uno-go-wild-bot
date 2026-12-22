"""Vision regression tests on frames captured from live Waydroid matches.

Skipped automatically when OpenCV is unavailable (e.g. /usr/bin/python3); run
with the project's `python3` (miniconda + opencv-python-headless) to execute.
"""

from __future__ import annotations

import unittest
from pathlib import Path

try:
    import cv2  # type: ignore
except Exception:  # pragma: no cover - optional dependency
    cv2 = None

if cv2 is not None:
    from uno_bot.vision import Vision
else:  # pragma: no cover
    Vision = None  # type: ignore

ROOT = Path(__file__).resolve().parent.parent
FRAMES = ROOT / "docs" / "evidence" / "frames"
HAS_LOCAL_ASSETS = (ROOT / "uno_bot" / "templates" / "glyphs.json").exists() and FRAMES.exists()


@unittest.skipIf(cv2 is None, "OpenCV not available in this Python")
@unittest.skipIf(not HAS_LOCAL_ASSETS, "local vision templates and evidence frames are not included")
class VisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v = Vision()

    def _labels(self, name):
        im = cv2.imread(str(FRAMES / name))
        self.assertIsNotNone(im, f"missing evidence frame {name}")
        hand = self.v.detect_hand(im)
        return im, [(h.card.label() if h.card else f"UNK:{h.raw}") for h in hand]

    def test_gowild_hand_seven_cards_and_top_blue5(self):
        im, labels = self._labels("hand-7cards-gowild.png")
        self.assertEqual(labels, [
            "wild_draw4", "green 7", "green reverse", "blue 8",
            "blue reverse", "blue reverse", "blue discard_all",
        ])
        top = self.v.detect_top_card(im)
        self.assertIsNotNone(top)
        self.assertEqual(top.card.label(), "blue 5")
        self.assertEqual(top.color.value, "blue")

    def test_hand_with_9_skip_wild_and_live_9(self):
        # Regression for the corrupted skip/9 templates.
        im, labels = self._labels("hand-7cards-wild3-9-skip.jpg")
        self.assertEqual(labels, [
            "wild", "red 3", "red 9", "red draw2", "red skip",
            "red reverse", "green draw2",
        ])

    def test_stack_prompt_top_draw2(self):
        im, labels = self._labels("stack-prompt-top-draw2.jpg")
        self.assertEqual(labels, [
            "red 2", "red 8", "red skip", "green 5", "green 6",
            "green skip", "blue draw2",
        ])
        top = self.v.detect_top_card(im)
        self.assertIsNotNone(top)
        self.assertEqual(top.card.label(), "red draw2")
        self.assertEqual(top.color.value, "red")

    def test_wild4_challenge_prompt_detected(self):
        im = cv2.imread(str(FRAMES / "wild4-challenge-prompt.jpg"))
        self.assertIsNotNone(im)
        pt = self.v.challenge_prompt_point(im)
        self.assertIsNotNone(pt)
        self.assertTrue(650 < pt[0] < 1400 and 1100 < pt[1] < 1350)

    def test_result_screen_detected(self):
        im = cv2.imread(str(FRAMES / "result-win.png"))
        self.assertIsNotNone(im)
        scr = self.v.classify_screen(im)
        self.assertEqual(scr.kind, "result")


if __name__ == "__main__":
    unittest.main()
