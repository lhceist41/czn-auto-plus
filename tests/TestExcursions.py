"""Check that the people on an Ark City map are found and read off real pixels, and that visits go to the right ones.

The map is a crop of a live capture, read with the OCR engine the app ships.
"""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
from onnxocr.onnx_paddleocr import ONNXPaddleOcr

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.en import excursion_map  # noqa: E402
from src.en.excursion_map import Person  # noqa: E402

# Four pins from the Academy, one with a 17 and one with pink hair, and the crop's top-left corner in the 1080p capture.
PINS = REPO_ROOT / "tests" / "images" / "excursion_pins.png"
CORNER = (160, 330)
# Each pin's portrait as 1080p pixels, with the number in its heart.
PEOPLE = {(227, 477): 15, (301, 393): 18, (542, 485): 15, (843, 440): 17}


class MapTask:
    """Just enough of a task to read a map with the real OCR engine."""

    engine = ONNXPaddleOcr(use_angle_cls=False, use_openvino=False)

    def __init__(self, height):
        """Draw the crop where it sat on an otherwise empty screen.

        Args:
            height: The capture's height in pixels.
        """
        pins = cv2.imread(str(PINS))
        self.frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
        left, top = CORNER
        self.frame[top:top + pins.shape[0], left:left + pins.shape[1]] = pins
        if height != 1080:
            self.frame = cv2.resize(self.frame, (height * 16 // 9, height), interpolation=cv2.INTER_AREA)

    def ocr(self, x, y, to_x, to_y, frame, frame_processor):
        """Read part of a frame the way `task.ocr` does."""
        height, width = frame.shape[:2]
        image = frame_processor(frame[round(y * height):round(to_y * height), round(x * width):round(to_x * width)])
        return [SimpleNamespace(name=text) for _, (text, _) in self.engine.ocr(image, cls=False)[0] or []]


class TestMap(unittest.TestCase):

    def test_every_person_is_read_at_either_size(self):
        # Plain OCR drops the 17, and an emulator can run at 720p. A wrong number sends a pass to the wrong person.
        for height in (1080, 720):
            with self.subTest(height=height):
                found = excursion_map.people(MapTask(height))
                self.assertEqual(len(PEOPLE), len(found))
                for (x, y), level in PEOPLE.items():
                    near = [person.level for person in found if abs(person.tap[0] - x / 1920) < 0.02 and abs(person.tap[1] - y / 1080) < 0.03]
                    self.assertEqual([level], near)

    def test_the_closest_under_twenty_goes_first(self):
        for levels, over, expected in (((15, 19, 21), False, 19), ((20, 21), False, None), ((20, 21), True, 20), ((18, 21), True, 18),
                                       ((None,), False, None), ((None,), True, None)):
            with self.subTest(levels=levels, over=over):
                chosen = excursion_map.choose([Person(level, (0.5, 0.5)) for level in levels], over)
                self.assertEqual(expected, chosen and chosen.level)


if __name__ == "__main__":
    unittest.main()
