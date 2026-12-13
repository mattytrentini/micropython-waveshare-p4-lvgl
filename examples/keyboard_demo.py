# SPDX-License-Identifier: MIT
"""Full QWERTY keyboard using the installed clinical demo's landscape adapter."""

import asyncio
import lvgl as lv
from clinical_demo import LandscapeDisplay


class KeyboardDemo:
    def __init__(self, display_class=LandscapeDisplay):
        self.board = display_class(brightness=0)
        try:
            screen = lv.screen_active()
            width = self.board.display.get_horizontal_resolution()
            height = self.board.display.get_vertical_resolution()
            title = lv.label(screen)
            title.set_text("Enter user ID")
            title.set_pos(20, 16)

            self.textarea = lv.textarea(screen)
            self.textarea.set_one_line(True)
            self.textarea.set_max_length(32)
            self.textarea.set_placeholder_text("User ID")
            self.textarea.set_size(width - 40, 56)
            self.textarea.set_pos(20, 56)

            self.keyboard = lv.keyboard(screen)
            self.keyboard.set_size(width, height * 2 // 3)
            self.keyboard.align(lv.ALIGN.BOTTOM_MID, 0, 0)
            self.keyboard.set_mode(lv.keyboard.MODE.TEXT_LOWER)
            self.keyboard.set_textarea(self.textarea)

            self.board.service()
            self.board.set_brightness(50)
        except BaseException:
            self.board.deinit()
            raise

    def deinit(self):
        self.board.deinit()


def main():
    app = KeyboardDemo()
    try:
        print("QWERTY keyboard ready; CTRL-C exits.")
        asyncio.run(app.board.run())
    finally:
        app.deinit()


if __name__ == "__main__":
    main()
