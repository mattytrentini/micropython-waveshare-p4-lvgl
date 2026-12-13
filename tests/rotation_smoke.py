# SPDX-License-Identifier: MIT
"""Check compact RGB565 output with native LVGL, without initializing hardware.

Install clinical_demo.py, then run with mpremote run tests/rotation_smoke.py.
Rectangular tiles expose stride errors hidden by square animation buffers.
"""

from array import array
import lvgl as lv
from clinical_demo import _prepare_rotation, _flush_rotated


class Output:
    def draw_bitmap(self, x1, y1, x2, y2, pixels):
        self.width = x2 - x1
        self.height = y2 - y1
        self.pixels = list(array("H", bytes(pixels[:self.width * self.height * 2])))


class RotationState:
    WIDTH = 20
    DRAW_LINES = 12
    ROTATIONS = (90, 180, 270)
    _callback_error = None

    def __init__(self):
        self.panel = Output()


if not lv.is_initialized():
    lv.init()
display = lv.display_create(20, 12)
try:
    for width, height in ((7, 3), (3, 7)):
        source = array("H", range(1, width * height + 1))
        area = lv.area_t()
        area.x1, area.y1 = 2, 1
        area.x2, area.y2 = width + 1, height
        expected = {
            90: [source[y * width + x] for x in range(width - 1, -1, -1)
                 for y in range(height)],
            180: list(reversed(source)),
            270: [source[y * width + x] for x in range(width)
                  for y in range(height - 1, -1, -1)],
        }
        for rotation in (90, 180, 270):
            state = RotationState()
            _prepare_rotation(state, rotation)
            display.set_rotation(rotation // 90)
            _flush_rotated(state, display, area, bytes(source))
            assert state._callback_error is None, state._callback_error
            output = state.panel
            size = (width, height) if rotation == 180 else (height, width)
            assert (output.width, output.height) == size
            assert output.pixels == expected[rotation], (width, height, rotation)
    print("PASS: exact RGB565 pixels for wide/tall tiles at 90/180/270 degrees")
finally:
    display.delete()
