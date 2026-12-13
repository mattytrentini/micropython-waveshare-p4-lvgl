"""Hardware smoke: colorbars, synchronous flushes, deterministic LVGL callbacks.

No touch is needed (touch=False). Run main() or execute this file. The screen
holds for seconds=5 after the callback exercise; CTRL-C always closes hardware.
This confirms callback execution, not visual correctness or tear-free scanout:
check RGB order, full-screen geometry, and backlight on the real panel.
"""

from time import sleep_ms, ticks_diff, ticks_ms
import lvgl as lv
from waveshare_p4 import init


def main(seconds=5):
    board = init(touch=False, brightness=50)
    timer = None
    counts = [0, 0, 0]
    try:
        screen = board.display.get_screen_active()
        screen.set_style_bg_color(lv.color_hex(0x202020), 0)
        title = lv.label(screen)
        title.set_text("RGB565 / 480 x 800\nR G B W K Y M C")
        title.set_style_text_color(lv.color_hex(0xFFFFFF), 0)
        title.align(lv.ALIGN.TOP_MID, 0, 15)
        colors = (0xFF0000, 0x00FF00, 0x0000FF, 0xFFFFFF,
                  0x000000, 0xFFFF00, 0xFF00FF, 0x00FFFF)
        bars = []
        for index, color in enumerate(colors):
            bar = lv.obj(screen)
            bar.remove_style_all()
            bar.set_pos(index * 60, 80)
            bar.set_size(60, 560)
            bar.set_style_bg_color(lv.color_hex(color), 0)
            bar.set_style_bg_opa(lv.OPA.COVER, 0)
            bars.append(bar)
        button = lv.button(screen)
        button.set_size(400, 90)
        button.align(lv.ALIGN.BOTTOM_MID, 0, -30)
        label = lv.label(button)
        label.set_text("Starting callback exercise")
        label.center()

        def clicked(event):
            counts[1] += 1
            label.set_text("Timer / event callbacks: %d" % counts[1])
            label.center()

        def periodic(timer):
            counts[0] += 1
            button.send_event(lv.EVENT.CLICKED, None)

        def flushed(event):
            counts[2] += 1

        callbacks = (clicked, periodic, flushed)
        button.add_event_cb(callbacks[0], lv.EVENT.CLICKED, None)
        board.display.add_event_cb(callbacks[2], lv.EVENT.FLUSH_FINISH, None)
        timer = lv.timer_create(callbacks[1], 10, None)
        if timer is None:
            raise MemoryError("LVGL timer allocation failed")
        start_tick = lv.tick_get()
        for _ in range(40):
            board.service(5)
        assert (lv.tick_get() - start_tick) & 0xFFFFFFFF == 200, "LVGL tick mismatch"
        assert counts[0] == 20, "LVGL timer callback mismatch"
        assert counts[1] == 20, "LVGL event callback mismatch"
        assert counts[2] > 0, "LVGL did not flush the colorbar scene"
        timer.delete()
        timer = None
        print("PASS: 200ms LVGL ticks; 20 timer + 20 event callbacks; %d flushes" % counts[2])
        print("Visually inspect color/geometry. Single-buffer scanout may tear.")
        start = ticks_ms()
        while ticks_diff(ticks_ms(), start) < seconds * 1000:
            board.service()
            sleep_ms(5)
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
