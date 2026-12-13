"""Run with CPython: python3 tests/check_soft_reset.py /dev/ttyACM0.

Requires mpremote and an installed waveshare_p4 package. Each command starts a
new VM. Leave a live display/native panel in the first VM deliberately: the
next soft reset must reclaim it and start with fresh LVGL roots and ticks.
"""

import subprocess
import sys


BEFORE_RESET = """
import lvgl as lv
from waveshare_p4 import init
assert lv.tick_get() == 0
assert lv.display_get_default() is None
board = init(touch=False)
lv.tick_inc(1234)
print('LVGL state before soft reset:', lv.tick_get())
"""

AFTER_RESET = """
import lvgl as lv
from waveshare_p4 import init
assert lv.tick_get() == 0, lv.tick_get()
assert lv.display_get_default() is None
board = init(touch=False)
before = lv.tick_get()
board.service(25)
assert lv.tick_get() - before == 25
board.deinit()
board.deinit()
print('PASS: fresh LVGL state and reusable DSI resources after soft reset')
"""


def main(port):
    for program in (BEFORE_RESET, AFTER_RESET):
        subprocess.run(
            ["mpremote", "connect", port, "exec", program],
            check=True, timeout=30,
        )


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/dev/ttyACM0")
