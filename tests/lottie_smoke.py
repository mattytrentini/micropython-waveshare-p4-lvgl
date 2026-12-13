# SPDX-License-Identifier: MIT
"""Real-board regression: mpremote connect /dev/ttyACM0 run tests/lottie_smoke.py.

Install all clinical example modules and clinical_activity.json first. Exercises
native pixel changes/looping and Stop, not only a timer or mock callback.
"""

import binascii
import gc
import lvgl as lv
from clinical_demo import ClinicalDemo

# Lottie's vector prerequisites expose matrix arrays. Verify the corrected
# binding reads/writes nested arrays and rejects wrong shapes without mutation.
matrix = lv.matrix_t()
expected = [[1, 2, 3], [4, 5, 6], [7, 8, 9]]
matrix.m = expected
assert matrix.m == expected
for wrong_shape in ([[1, 2, 3]], [[1, 2], [3, 4], [5, 6]]):
    try:
        matrix.m = wrong_shape
    except ValueError:
        pass
    else:
        raise AssertionError("matrix accepted the wrong array dimensions")
    assert matrix.m == expected
print("PASS: multidimensional matrix conversion and dimension boundaries")

app = ClinicalDemo(brightness=0)
try:
    animation = app.animation
    start = animation.state()
    first_pixels = binascii.crc32(animation._buffer)
    previous_frame = start["frame"]
    wrapped = False
    changed_pixels = False
    for iteration in range(56):
        # ThorVG owns native arrays that must survive MicroPython collections.
        if iteration % 7 == 0:
            gc.collect()
        app.board.service(50)
        frame = animation.state()["frame"]
        wrapped = wrapped or frame < previous_frame
        previous_frame = frame
        changed_pixels = changed_pixels or binascii.crc32(animation._buffer) != first_pixels
    assert animation.state()["duration_ms"] == 2400
    assert wrapped, "Lottie did not loop"
    assert changed_pixels, "native Lottie pixels did not animate"
    app.view.buttons[0].send_event(lv.EVENT.CLICKED, None)
    assert not app.view.buttons[1].has_state(lv.STATE.DISABLED)
    assert not animation.state()["paused"]
    app.view.stop_button.send_event(lv.EVENT.CLICKED, None)
    paused = animation.state()
    paused_pixels = binascii.crc32(animation._buffer)
    for _ in range(10):
        app.board.service(100)
    assert animation.state()["paused"]
    assert animation.state()["frame"] == paused["frame"]
    assert binascii.crc32(animation._buffer) == paused_pixels
    assert all(button.has_state(lv.STATE.DISABLED) for button in app.view.buttons)
    assert not app.view.stop_button.has_state(lv.STATE.DISABLED)
finally:
    app.deinit()
    app.deinit()
print("PASS: native Lottie loops through GC; Stop freezes pixels; native teardown is idempotent")
