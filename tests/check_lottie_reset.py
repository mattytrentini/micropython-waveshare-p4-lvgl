# SPDX-License-Identifier: MIT
"""CPython: python3 tests/check_lottie_reset.py /dev/ttyACM0.

Requires the installed clinical application and JSON asset. Intentionally leave
native ThorVG objects alive in one VM, then require fresh, working rendering in
the next VM. No fake renderer or explicit pre-reset application cleanup.
"""

import subprocess
import sys


BEFORE_RESET = """
import gc, lvgl as lv
from clinical_demo import ClinicalDemo
assert lv.tick_get() == 0
assert lv.display_get_default() is None
app = ClinicalDemo(brightness=0)
app.board.service(200)
gc.collect()
app.board.service(100)
assert app.animation.state()['frame'] > 0
print('Live Lottie left for soft reset:', app.animation.state())
"""

AFTER_RESET = """
import binascii, gc, lvgl as lv
from clinical_demo import ClinicalDemo
assert lv.tick_get() == 0
assert lv.display_get_default() is None
app = ClinicalDemo(brightness=0)
try:
    initial = binascii.crc32(app.animation._buffer)
    gc.collect()
    app.board.service(300)
    assert binascii.crc32(app.animation._buffer) != initial
    assert not app.animation.state()['paused']
    print('PASS: fresh LVGL/ThorVG state and animated pixels after live-Lottie soft reset')
finally:
    app.deinit()
"""


def main(port):
    for program in (BEFORE_RESET, AFTER_RESET):
        subprocess.run(
            ["mpremote", "connect", port, "exec", program],
            check=True, timeout=30,
        )


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/dev/ttyACM0")
