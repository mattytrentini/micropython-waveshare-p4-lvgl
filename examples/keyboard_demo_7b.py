# SPDX-License-Identifier: MIT
"""Full-width QWERTY keyboard on the Waveshare ESP32-P4 7B."""

import asyncio
from clinical_demo_7b import LandscapeDisplay7B
from keyboard_demo import KeyboardDemo


def main():
    app = KeyboardDemo(display_class=LandscapeDisplay7B)
    try:
        print("7B QWERTY keyboard ready; CTRL-C exits.")
        asyncio.run(app.board.run())
    finally:
        app.deinit()


if __name__ == "__main__":
    main()
