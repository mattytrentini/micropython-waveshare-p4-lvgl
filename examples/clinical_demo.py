# SPDX-License-Identifier: MIT
"""Landscape clinical-style UI example; no instrument control or safety function.

Install clinical_ui.py and clinical_lottie.py alongside this file; copy the
original assets/activity.json to /clinical_activity.json. Native LVGL Lottie
and ThorVG bindings are required. Run main(rotation=90), or use 270 for the
opposite landscape orientation. No board definition changes are needed.
"""

import asyncio
from uctypes import addressof
import lvgl as lv
from waveshare_p4.display import BoardDisplay
from clinical_ui import WorkflowView
from clinical_lottie import ActivityAnimation, DEFAULT_ASSET_PATH


# Share rotation without cooperative multiple inheritance: MicroPython's
# super() does not implement CPython's full C3 method-resolution order.
def _prepare_rotation(self, rotation):
    if rotation not in self.ROTATIONS:
        raise ValueError("unsupported display rotation")
    self._rotation_storage = None
    self._rotation_buffer = None
    self._rotation_area = None
    if rotation:
        alignment = lv.DRAW_BUF_ALIGN
        size = self.WIDTH * self.DRAW_LINES * 2
        self._rotation_storage = bytearray(size + alignment - 1)
        offset = -addressof(self._rotation_storage) % alignment
        self._rotation_buffer = memoryview(self._rotation_storage)[offset:offset + size]
        self._rotation_area = lv.area_t()


def _set_rotation(self, rotation):
    try:
        # LVGL's rotation enum counts clockwise quarter turns.
        self.display.set_rotation(rotation // 90)
    except BaseException:
        self.deinit()
        raise


def _flush_rotated(self, display, area, px_map):
    rotation = display.get_rotation()
    if rotation == lv.DISPLAY_ROTATION._0:
        return BoardDisplay._flush(self, display, area, px_map)
    try:
        if self._callback_error is None:
            width = area.x2 - area.x1 + 1
            height = area.y2 - area.y1 + 1
            size = width * height * 2
            if size > len(self._rotation_buffer):
                raise ValueError("rotated flush exceeds the partial draw buffer")
            target = self._rotation_area
            target.x1, target.y1 = area.x1, area.y1
            target.x2, target.y2 = area.x2, area.y2
            display.rotate_area(target)
            # RGB565, tightly packed (the base driver requires stride align 1).
            lv.draw_sw_rotate(
                px_map, self._rotation_buffer, width, height,
                width * 2, (target.x2 - target.x1 + 1) * 2,
                rotation, lv.COLOR_FORMAT.RGB565,
            )
            self.panel.draw_bitmap(
                target.x1, target.y1, target.x2 + 1, target.y2 + 1,
                self._rotation_buffer,
            )
    except Exception as error:
        self._callback_error = error
    finally:
        display.flush_ready()


class LandscapeDisplay(BoardDisplay):
    """Rotate the 4.3-inch portrait panel into landscape."""

    ROTATIONS = (90, 270)

    def __init__(self, rotation=90, **kwargs):
        _prepare_rotation(self, rotation)
        super().__init__(**kwargs)
        _set_rotation(self, rotation)

    def _flush(self, display, area, px_map):
        return _flush_rotated(self, display, area, px_map)


class ClinicalDemo:
    """Click-to-advance demonstration, not a clinical workflow state machine."""

    def __init__(self, rotation=90, touch=True, brightness=50,
                 asset_path=DEFAULT_ASSET_PATH, display_class=LandscapeDisplay):
        self.view = None
        self.animation = None
        self.board = display_class(rotation=rotation, touch=touch, brightness=0)
        try:
            self.view = WorkflowView(on_step=self._step, on_stop=self._stop)
            self.view.root.align(lv.ALIGN.CENTER, 0, 0)
            self.animation = ActivityAnimation(self.view.animation_parent, asset_path)
            self.board.service()
            self.board.set_brightness(brightness)
        except BaseException:
            self.deinit()
            raise

    def _step(self, step):
        print("DEMO: step %d requested (no equipment action)" % step)
        if step == 8:
            self.animation.pause()
            self.view.set_enabled_steps(())
            self.view.set_active_step(None)
            self.view.set_status("Demo complete")
            self.view.set_instructions(
                "Demonstration\ncomplete",
                "All actions requested.\nNo equipment control.\nRestart to reset.",
                "Complete",
            )
        else:
            self.view.set_enabled_steps((step + 1,))
            self.view.set_active_step(step + 1)
            self.view.set_status("Demo: step %d requested" % step)
            self.view.set_instructions(
                "Next demo action",
                "Step %d requested.\nTap highlighted action.\nStop disables actions." % step,
                "Demo only",
            )

    def _stop(self):
        print("DEMO: Stop requested (software UI only)")
        self.animation.pause()
        self.view.set_stopped()
        self.view.set_status("Stopped - demonstration only")
        self.view.set_instructions(
            "Stopped",
            "Animation paused.\nSoftware demo only.\nRestart to reset.",
            "Stopped",
        )

    def deinit(self):
        """Release the Lottie renderer while its buffers and display still live."""
        try:
            if self.animation is not None:
                self.animation.deinit()
                self.animation = None
        finally:
            # Also clean partially initialized views after an asset/API failure.
            # If widget deletion raises, keep its buffer owner alive here.
            self.board.deinit()
            self.view = None


def main(rotation=90):
    app = ClinicalDemo(rotation=rotation)
    try:
        print("Clinical UI ready: 800x480, rotation=%d; CTRL-C exits." % rotation)
        asyncio.run(app.board.run())
    finally:
        app.deinit()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
