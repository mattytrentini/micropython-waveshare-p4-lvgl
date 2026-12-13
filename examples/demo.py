"""Copy to the device after installing waveshare_p4, then run/import main().

Touch the button to count presses. The animation proves the cooperative LVGL
loop continues without input. CTRL-C exits asyncio and releases all resources.
No lv_utils, IRQ timer or additional FreeRTOS task is used.
"""

import asyncio
import lvgl as lv
from waveshare_p4 import init


def main():
    board = init(brightness=50)
    timer = None
    try:
        screen = board.display.get_screen_active()
        screen.set_style_bg_color(lv.color_hex(0x142238), 0)
        title = lv.label(screen)
        title.set_text("Waveshare ESP32-P4\n480 x 800 / LVGL RGB565")
        title.set_style_text_color(lv.color_hex(0xFFFFFF), 0)
        title.align(lv.ALIGN.TOP_MID, 0, 60)
        button = lv.button(screen)
        button.set_size(320, 120)
        button.center()
        label = lv.label(button)
        label.set_text("Touch me: 0")
        label.center()
        status = lv.label(screen)
        status.set_style_text_color(lv.color_hex(0xFFFFFF), 0)
        status.align(lv.ALIGN.BOTTOM_MID, 0, -90)
        counts = [0, 0]

        def clicked(event):
            counts[0] += 1
            label.set_text("Touch me: %d" % counts[0])
            label.center()

        def heartbeat(timer):
            counts[1] += 1
            status.set_text("Cooperative timer: %d" % counts[1])
            status.align(lv.ALIGN.BOTTOM_MID, 0, -90)

        # Retain these Python callback objects through the entire run.
        callbacks = (clicked, heartbeat)
        button.add_event_cb(callbacks[0], lv.EVENT.CLICKED, None)
        timer = lv.timer_create(callbacks[1], 500, None)
        if timer is None:
            raise MemoryError("LVGL timer allocation failed")
        print("Touch the button; CTRL-C stops the demo.")
        # Keep hardware cleanup outside asyncio.run: CTRL-C may interrupt the
        # event loop's I/O wait rather than be delivered inside its coroutine.
        asyncio.run(board.run())
    finally:
        try:
            if timer is not None:
                timer.delete()
        finally:
            board.deinit()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
