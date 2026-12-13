# SPDX-License-Identifier: MIT
"""Original vector activity indicator for the clinical software-only demo.

Copy assets/activity.json to /clinical_activity.json on the board. The authored
asset is 128 x 128, 60 frames at 25 fps: one 2400 ms orbit/breathing cycle.
Requires native LVGL Lottie, canvas and ThorVG support, not a Python fallback.
"""

from uctypes import addressof
import lvgl as lv


DEFAULT_ASSET_PATH = "/clinical_activity.json"
_CYCLE_MS = 2400
_SIZE = 128


class ActivityAnimation:
    """Own the widget and every Python buffer borrowed by native rendering.

    Call deinit() before deleting the parent/display. ``anim`` exposes LVGL's
    live animation; state() snapshots its frame/time for on-device inspection.
    Alternate asset paths must contain the same 60-frame, 25 fps animation.
    """

    def __init__(self, parent, asset_path=DEFAULT_ASSET_PATH):
        self.widget = None
        self.anim = None
        self._storage = None
        self._buffer = None
        self._source = None
        if not hasattr(lv, "lottie"):
            raise RuntimeError(
                "ClinicalDemo requires firmware with LV_USE_LOTTIE=1 and "
                "LV_USE_THORVG_INTERNAL=1; rebuild the native LVGL bindings"
            )
        for method in ("set_duration", "pause", "is_paused"):
            if not hasattr(lv.anim_t, method):
                raise RuntimeError("ClinicalDemo requires lv.anim_t.%s in the native bindings" % method)
        try:
            with open(asset_path, "rb") as source:
                self._source = source.read()
        except OSError as error:
            raise OSError("Cannot read Lottie asset %s; copy examples/assets/activity.json there: %s" % (asset_path, error))

        alignment = lv.DRAW_BUF_ALIGN
        size = _SIZE * _SIZE * 4
        self._storage = bytearray(size + alignment - 1)
        offset = -addressof(self._storage) % alignment
        self._buffer = memoryview(self._storage)[offset:offset + size]
        try:
            self.widget = lv.lottie(parent)
            self.widget.set_pos(0, 0)
            self.widget.remove_flag(lv.obj.FLAG.SCROLLABLE | lv.obj.FLAG.CLICKABLE)
            self.widget.set_buffer(_SIZE, _SIZE, self._buffer)
            # Read through MicroPython's filesystem, not ThorVG's native FS API.
            self.widget.set_src_data(self._source, len(self._source))
            self.anim = self.widget.get_anim()
            if self.anim.end_value != 60:
                raise ValueError("Lottie asset must load as the supplied 60-frame activity animation")
            # Pinned lv_lottie_set_src_data assumes 60 fps even for a 25 fps asset.
            self.anim.set_duration(_CYCLE_MS)
        except BaseException:
            self.deinit()
            raise

    def pause(self):
        """Freeze the current native frame; no timer or synthetic replacement."""
        if self.anim is not None:
            self.anim.pause()

    def state(self):
        """Return a live native animation snapshot, or None after teardown."""
        if self.anim is None:
            return None
        return {
            "frame": self.anim.current_value,
            "elapsed_ms": self.anim.act_time,
            "duration_ms": self.anim.get_time(),
            # The generated struct has an is_paused field that shadows its
            # same-named method on instances; invoke the class method explicitly.
            "paused": lv.anim_t.is_paused(self.anim),
        }

    def deinit(self):
        """Delete native renderer first, then release the buffers it borrowed."""
        if self.widget is not None:
            self.widget.delete()
            self.widget = None
        self.anim = None
        self._buffer = None
        self._storage = None
        self._source = None
