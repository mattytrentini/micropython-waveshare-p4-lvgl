# SPDX-License-Identifier: MIT
"""Presentation-only, landscape LVGL 9 clinical workflow demonstration.

Create WorkflowView after the caller has initialized a landscape LVGL display.
Keep the view alive while its widgets exist. No board, sensor, actuator, timing,
workflow progression, or hardware emergency-stop functionality is provided.
Callbacks report selections only; the caller owns all state transitions.
"""

import lvgl as lv


_STEP_NAMES = (
    "Cartridge Self-Test",
    "Prime Cartridge",
    "Reagent Check",
    "Flow Sample",
    "Run Protocol",
    "Collect Oocytes",
    "Drain Cartridge",
    "Done",
)

_WHITE = 0xFFFFFF
_INK = 0x292632
_MUTED = 0x66616E
_PURPLE = 0x79549F
_ACTIVE = 0x67418F
_PRESSED = 0x50316E
_DISABLED = 0xA6A6AF
_LINE = 0xDCD8E1
_RED = 0xD73349


def _panel(parent, x, y, width, height, border=False):
    obj = lv.obj(parent)
    obj.remove_style_all()
    obj.set_pos(x, y)
    obj.set_size(width, height)
    obj.remove_flag(lv.obj.FLAG.SCROLLABLE | lv.obj.FLAG.CLICKABLE)
    obj.set_style_bg_color(lv.color_hex(_WHITE), 0)
    obj.set_style_bg_opa(255, 0)
    if border:
        obj.set_style_border_color(lv.color_hex(_LINE), 0)
        obj.set_style_border_width(1, 0)
    return obj


def _label(parent, text, x, y, width, height, font, color=_INK,
           centered=False):
    label = lv.label(parent)
    label.set_pos(x, y)
    label.set_size(width, height)
    label.set_style_text_font(font, 0)
    label.set_style_text_color(lv.color_hex(color), 0)
    label.set_long_mode(lv.label.LONG_MODE.CLIP)
    if centered:
        label.set_style_text_align(lv.TEXT_ALIGN.CENTER, 0)
    label.set_text(text)
    return label


def _button(parent, x, y, width, height, color, pressed):
    button = lv.button(parent)
    button.remove_style_all()
    button.set_pos(x, y)
    button.set_size(width, height)
    button.remove_flag(lv.obj.FLAG.SCROLLABLE)
    button.set_style_radius(8, 0)
    button.set_style_bg_opa(255, 0)
    button.set_style_bg_color(lv.color_hex(color), 0)
    button.set_style_bg_color(lv.color_hex(pressed), lv.STATE.PRESSED)
    button.set_style_text_color(lv.color_hex(_WHITE), 0)
    return button


class _Layout:
    """Scale widget geometry, not rendered pixels, from the 800x480 design."""

    def __init__(self, width, height):
        self.width = width
        self.height = height

    def x(self, value):
        return value * self.width // 800

    def y(self, value):
        return value * self.height // 480

    def rect(self, x, y, width, height):
        return self.x(x), self.y(y), self.x(width), self.y(height)

    def panel(self, parent, x, y, width, height, border=False):
        return _panel(parent, *self.rect(x, y, width, height), border=border)

    def label(self, parent, text, x, y, width, height, font, color=_INK,
              centered=False):
        if self.width >= 1000 and font.line_height < lv.font_montserrat_16.line_height:
            font = lv.font_montserrat_16
        return _label(parent, text, *self.rect(x, y, width, height),
                      font, color, centered)

    def button(self, parent, x, y, width, height, color, pressed):
        return _button(parent, *self.rect(x, y, width, height), color, pressed)


class WorkflowView:
    """Full-parent view with explicit, caller-controlled workflow state.

    ``buttons[step - 1]`` and ``stop_button`` are public LVGL buttons.
    ``on_step(step)`` receives a 1-based enabled selection; ``on_stop()``
    receives a software Stop selection. Neither callback advances the view.
    Use the setters rather than mutating enabled_steps or active_step directly.
    ``animation_parent`` is a 128 x 128 host in the right instruction panel;
    the caller owns any animation it creates there and must delete it first.
    The parent must provide at least 800 x 480 pixels; no scrolling is used.
    """

    def __init__(self, parent=None, on_step=None, on_stop=None):
        if parent is None:
            parent = lv.screen_active()
        parent.update_layout()
        self._layout = _Layout(parent.get_content_width(), parent.get_content_height())
        button_font = (lv.font_montserrat_24 if self._layout.width >= 1000
                       else lv.font_montserrat_16)
        self.on_step = on_step
        self.on_stop = on_stop
        self.enabled_steps = set()
        self.active_step = None
        self.buttons = []
        self._step_states = []
        # Retain every Python event callback for the lifetime of this view.
        self._callbacks = []
        self.root = self._layout.panel(parent, 0, 0, 800, 480)
        self.root.set_style_text_font(lv.font_montserrat_14, 0)

        self._layout.label(self.root, "OvaReady", 16, 8, 300, 29,
               lv.font_montserrat_24)
        self._status = self._layout.label(self.root, "", 16, 38, 410, 18,
                              lv.font_montserrat_14, _MUTED)
        self._layout.label(self.root, "DEMONSTRATION ONLY", 444, 14, 340, 22,
               lv.font_montserrat_16, _PURPLE, centered=True)
        self._layout.label(self.root, "No medical equipment control", 444, 37, 340, 18,
               lv.font_montserrat_14, _MUTED, centered=True)
        self._divider(0, 63, 800)

        # Two columns, four rows: all eight actions remain visible together.
        for index, name in enumerate(_STEP_NAMES):
            step = index + 1
            x = 16 + (index % 2) * 274
            y = 76 + (index // 2) * 80
            button = self._layout.button(self.root, x, y, 262, 70, _PURPLE, _PRESSED)
            button.set_style_bg_color(lv.color_hex(_ACTIVE), lv.STATE.CHECKED)
            button.set_style_border_color(lv.color_hex(0xBBA1D5),
                                          lv.STATE.CHECKED)
            button.set_style_border_width(3, lv.STATE.CHECKED)
            button.set_style_bg_color(lv.color_hex(_DISABLED),
                                      lv.STATE.DISABLED)
            button.set_style_border_width(0, lv.STATE.DISABLED)
            button.set_style_opa(255, lv.STATE.DISABLED)
            # Labels sit inside the active state's three-pixel border.
            self._layout.label(button, "%d  %s" % (step, name), 5, 16, 246, 23,
                               button_font, _WHITE, centered=True)
            state = self._layout.label(button, "", 5, 43, 246, 17,
                           lv.font_montserrat_14, _WHITE, centered=True)
            self.buttons.append(button)
            self._step_states.append(state)
            callback = self._step_callback(step)
            self._callbacks.append(callback)
            button.add_event_cb(callback, lv.EVENT.CLICKED, None)

        instructions = self._layout.panel(self.root, 568, 76, 216, 254, border=True)
        self._instruction_title = self._layout.label(instructions, "", 11, 8, 192, 40, lv.font_montserrat_16)
        # Keep the native Lottie buffer at 128x128, centered in its larger slot.
        self.animation_parent = _panel(
            instructions, (self._layout.x(216) - 2 - 128) // 2,
            self._layout.y(50) + (self._layout.y(128) - 128) // 2,
            128, 128,
        )
        self._instruction_text = self._layout.label(instructions, "", 11, 186, 192, 60, lv.font_montserrat_14)
        self._instruction_text.set_style_text_line_space(2, 0)
        estimate = self._layout.panel(self.root, 568, 342, 216, 44, border=True)
        self._estimate = self._layout.label(estimate, "", 10, 13, 194, 20,
                                lv.font_montserrat_14, _MUTED)

        self._divider(0, 402, 800)
        self._layout.label(self.root, "DEMO TELEMETRY - SAMPLE VALUES", 16, 412, 530, 18,
               lv.font_montserrat_14, _MUTED)
        self._temperature = self._layout.label(self.root, "", 16, 443, 145, 20,
                                   lv.font_montserrat_14)
        self._door = self._layout.label(self.root, "", 177, 443, 172, 20,
                            lv.font_montserrat_14)
        self._hatch = self._layout.label(self.root, "", 365, 443, 187, 20,
                             lv.font_montserrat_14)

        self.stop_button = self._layout.button(self.root, 568, 412, 216, 56,
                                   _RED, 0xA82237)
        self._layout.label(self.stop_button, "Stop", 8, 4, 200, 29,
               lv.font_montserrat_24, _WHITE, centered=True)
        self._layout.label(self.stop_button, "Software demo only", 8, 35, 200, 17,
               lv.font_montserrat_14, _WHITE, centered=True)
        self._callbacks.append(self._stop_clicked)
        self.stop_button.add_event_cb(self._callbacks[-1], lv.EVENT.CLICKED,
                                      None)

        self.set_enabled_steps((1,))
        self.set_active_step(1)
        self.set_status("Ready for demo preparation")
        self.set_instructions(
            "Cartridge Self-Test",
            "Load demo cartridge.\n"
            "Close door, then select\n"
            "highlighted step 1.",
            "2 minutes (demo)",
        )
        self.set_telemetry("36.8", "Closed", "Closed")

    def _divider(self, x, y, width):
        line = self._layout.panel(self.root, x, y, width, 1)
        line.set_style_bg_color(lv.color_hex(_LINE), 0)

    def _step_callback(self, step):
        def clicked(event):
            if (step in self.enabled_steps
                    and not self.buttons[step - 1].has_state(lv.STATE.DISABLED)
                    and self.on_step is not None):
                self.on_step(step)
        return clicked

    def _stop_clicked(self, event):
        if (not self.stop_button.has_state(lv.STATE.DISABLED)
                and self.on_stop is not None):
            self.on_stop()

    def _refresh_steps(self):
        for index, button in enumerate(self.buttons):
            step = index + 1
            enabled = step in self.enabled_steps
            if enabled:
                button.remove_state(lv.STATE.DISABLED)
            else:
                button.add_state(lv.STATE.DISABLED)
            if step == self.active_step:
                button.add_state(lv.STATE.CHECKED)
            else:
                button.remove_state(lv.STATE.CHECKED)
            if not enabled:
                state = "DISABLED"
            elif step == self.active_step:
                state = "ACTIVE"
            else:
                state = "READY"
            self._step_states[index].set_text(state)

    def set_enabled_steps(self, steps):
        """Enable the supplied iterable of 1-based step IDs, disabling others."""
        self.enabled_steps = set(steps)
        self._refresh_steps()

    def set_active_step(self, step):
        """Highlight a 1-based step, or None; this never enables a button."""
        self.active_step = step
        self._refresh_steps()

    def set_status(self, text):
        """Set the short, single-line header status."""
        self._status.set_text(str(text))

    def set_instructions(self, title, text, estimate=""):
        """Set panel text (short explicit lines), with an optional time string.

        The title has space for two 16-pixel-font lines and the body for three
        14-pixel-font lines below the animation. Overlong text is clipped.
        """
        self._instruction_title.set_text(str(title))
        self._instruction_text.set_text(str(text))
        self._estimate.set_text("Est. time: %s" % estimate if estimate else "")

    def set_telemetry(self, temperature, door, hatch):
        """Display sample values; temperature is a Celsius value without units.

        Door and hatch are short display strings, for example 'Closed'. Values
        are supplied by the caller, not read from any sensor or interlock.
        """
        self._temperature.set_text("Temp: %s C" % temperature)
        self._door.set_text("Door: %s" % door)
        self._hatch.set_text("Hatch: %s" % hatch)

    def set_stopped(self):
        """Display a software demo stop; no hardware stop signal is produced.

        All workflow actions are disabled, but Stop stays enabled. The caller
        may explicitly set new state later; this is not a hardware interlock.
        """
        self.set_enabled_steps(())
        self.set_active_step(None)
        self.stop_button.remove_state(lv.STATE.DISABLED)
        self.set_status("Demo stopped - workflow actions disabled")
        self.set_instructions(
            "Demo stopped",
            "Actions disabled.\n"
            "Software demo only.\n"
            "No equipment control.",
        )
