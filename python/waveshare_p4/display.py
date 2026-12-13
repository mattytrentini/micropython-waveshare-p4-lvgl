"""480x800 ST7701/GT911 board support for the Waveshare ESP32-P4 4.3-inch.

Requires firmware with the pinned LVGL binding and _p4_dsi compiled in; mip
cannot install those native modules. All callbacks and service() run in the
MicroPython VM. Do not run lv_utils or another LVGL tick/task loop alongside
this driver. A single native scanout framebuffer is used: tearing is possible.
The LVGL partial buffer is copied synchronously, not retained by native code.
"""

from time import sleep_ms, ticks_diff, ticks_ms
from uctypes import addressof
from machine import I2C, PWM, Pin

try:
    import lvgl as lv
except ImportError:
    raise ImportError("waveshare_p4.display requires firmware with compiled lvgl")
try:
    from _p4_dsi import DSIPanel
except ImportError:
    raise ImportError("waveshare_p4.display requires firmware with compiled _p4_dsi")

from .gt911 import GT911

_owner = None


class BoardDisplay:
    WIDTH = 480
    HEIGHT = 800
    DRAW_LINES = 40
    _BACKLIGHT_PIN = 26
    _RESET_PIN = 27
    _RESET_PULSE_MS = 10
    _RESET_SETTLE_MS = 120
    _TOUCH_ADDRESS = 0x5D
    _TOUCH_INVERT_X = False
    _TOUCH_INVERT_Y = False
    _PANEL_CONFIG = dict(
        hsync=12, hbp=42, hfp=42, vsync=8, vbp=2, vfp=60,
        lanes=2, lane_rate=500, pixel_clock=30000000,
        ldo_channel=3, ldo_mv=2500,
    )

    def __init__(self, *, touch=True, i2c=None, brightness=50,
                 touch_address=None, swap_xy=False,
                 invert_x=None, invert_y=None):
        """Initialize hardware, leaving cooperative servicing to the caller.

        i2c is borrowed when provided. Otherwise touch=True creates I2C0 on
        SDA7/SCL8 at 400kHz, owned by this object. Brightness is 0..100 percent;
        PWM duty is inverted electrically. Pins, timings and touch defaults
        follow the board class (GPIO26 backlight on the 4.3-inch board).
        Only one BoardDisplay, including subclasses, may own DSI at once.
        """
        global _owner
        if _owner is not None:
            raise RuntimeError("deinit the existing BoardDisplay first")
        if not 0 <= brightness <= 100:
            raise ValueError("brightness must be between 0 and 100")
        if lv.DRAW_BUF_STRIDE_ALIGN != 1:
            raise RuntimeError("_p4_dsi requires LV_DRAW_BUF_STRIDE_ALIGN=1")
        self.display = None
        self.touch = None
        self.panel = None
        self.i2c = i2c
        self._owns_i2c = False
        self._reset = None
        self._touch_reset = None
        self._backlight_pin = None
        self._pwm = None
        self._draw_storage = None
        self._draw_buffer = None
        self._flush_cb = self._flush
        self._callback_error = None
        self._task = None
        self._running = False
        self._servicing = False
        self._closed = False
        self._last_tick = ticks_ms()
        _owner = self
        try:
            # Off before PWM muxing and before acquiring any DSI resources.
            self._backlight_pin = Pin(self._BACKLIGHT_PIN, Pin.OUT, value=1)
            self._reset = Pin(self._RESET_PIN, Pin.OUT, value=0)
            self._pwm = PWM(self._backlight_pin, freq=5000, duty_u16=65535)
            self.panel = DSIPanel(
                width=self.WIDTH, height=self.HEIGHT,
                **self._PANEL_CONFIG,
            )
            # Reset active low; allow the rail and controller to settle.
            sleep_ms(self._RESET_PULSE_MS)
            self._reset.value(1)
            sleep_ms(self._RESET_SETTLE_MS)
            self._init_panel()
            self.panel.start()
            if not lv.is_initialized():
                lv.init()
            self.display = lv.display_create(self.WIDTH, self.HEIGHT)
            if self.display is None:
                raise MemoryError("LVGL display allocation failed")
            self.display.set_default()
            self.display.set_color_format(lv.COLOR_FORMAT.RGB565)
            size = self.WIDTH * self.DRAW_LINES * 2
            alignment = lv.DRAW_BUF_ALIGN
            self._draw_storage = bytearray(size + alignment - 1)
            offset = -addressof(self._draw_storage) % alignment
            self._draw_buffer = memoryview(self._draw_storage)[offset:offset + size]
            self.display.set_buffers(
                self._draw_buffer, None, size, lv.DISPLAY_RENDER_MODE.PARTIAL
            )
            self.display.set_flush_cb(self._flush_cb)
            if touch:
                if self.i2c is None:
                    self.i2c = I2C(0, sda=Pin(7), scl=Pin(8), freq=400000)
                    self._owns_i2c = True
                if touch_address is None:
                    touch_address = self._TOUCH_ADDRESS
                self.touch = self._create_touch(touch_address)
                # Fail on an absent controller without rewriting configuration.
                self.touch.product_id()
                self.touch.attach(
                    self.display, width=self.WIDTH, height=self.HEIGHT,
                    swap_xy=swap_xy,
                    invert_x=self._TOUCH_INVERT_X if invert_x is None else invert_x,
                    invert_y=self._TOUCH_INVERT_Y if invert_y is None else invert_y,
                )
            self._last_tick = ticks_ms()
            self.service()
            self.set_brightness(brightness)
        except BaseException:
            try:
                self.deinit()
            except Exception:
                # Preserve the initialization error after attempting every close.
                pass
            raise

    def _init_panel(self):
        from .st7701 import INIT_COMMANDS
        # ST7701 page 0, RGB order, 16-bit RGB565, then vendor registers.
        self.panel.tx_param(0xFF, b"\x77\x01\x00\x00\x00")
        self.panel.tx_param(0x36, b"\x00")
        self.panel.tx_param(0x3A, b"\x55")
        self._send_commands(INIT_COMMANDS)

    def _send_commands(self, commands):
        for command, data, delay_ms in commands:
            self.panel.tx_param(command, data)
            if delay_ms:
                sleep_ms(delay_ms)

    def _create_touch(self, address):
        # The 4.3-inch board retains its no-reset, explicit-address behavior.
        return GT911(self.i2c, address=address)

    def _check_open(self):
        if self._closed:
            raise RuntimeError("BoardDisplay has been deinitialized")

    def _flush(self, display, area, px_map):
        try:
            if self._callback_error is None:
                size = (area.x2 - area.x1 + 1) * (area.y2 - area.y1 + 1) * 2
                self.panel.draw_bitmap(
                    area.x1, area.y1, area.x2 + 1, area.y2 + 1,
                    px_map.__dereference__(size),
                )
        except Exception as error:
            # The binding traps Python callback exceptions. Transport the real
            # failure back to service() instead of only printing and losing it.
            self._callback_error = error
        finally:
            # The native CPU copy has completed (or failed), so LVGL may reuse
            # px_map immediately. No Python pointer survives this callback.
            display.flush_ready()

    def set_brightness(self, percent):
        self._check_open()
        if not 0 <= percent <= 100:
            raise ValueError("brightness must be between 0 and 100")
        self._pwm.duty_u16(65535 - int(percent * 65535 / 100))

    def service(self, elapsed_ms=None):
        """Advance LVGL and handle timers/flush/input in VM context.

        With no argument use wrap-safe elapsed wall time. Passing an explicit
        nonnegative elapsed_ms supports deterministic callback/tick exercises;
        it substitutes for wall time, never adds to it. Do not call from an ISR
        or recursively from an LVGL callback. User-created LVGL timers remain
        the caller's responsibility and must be deleted before deinit().
        """
        self._check_open()
        if self._servicing:
            raise RuntimeError("recursive LVGL service")
        now = ticks_ms()
        if elapsed_ms is None:
            elapsed_ms = max(0, ticks_diff(now, self._last_tick))
        if not isinstance(elapsed_ms, int) or elapsed_ms < 0:
            raise ValueError("elapsed_ms must be a nonnegative integer")
        self._last_tick = now
        if self._callback_error is not None:
            raise self._callback_error
        if self.touch is not None and self.touch.error is not None:
            raise self.touch.error
        self._servicing = True
        try:
            lv.tick_inc(elapsed_ms)
            delay = lv.timer_handler()
            if self._callback_error is not None:
                raise self._callback_error
            if self.touch is not None and self.touch.error is not None:
                raise self.touch.error
            return delay
        finally:
            self._servicing = False

    async def run(self, period_ms=5):
        """Cooperatively service until cancelled or deinitialized; no ISR timer."""
        import asyncio
        self._check_open()
        if period_ms <= 0:
            raise ValueError("period_ms must be positive")
        if self._running:
            raise RuntimeError("LVGL service loop is already running")
        self._running = True
        self._last_tick = ticks_ms()
        try:
            while not self._closed:
                self.service()
                await asyncio.sleep_ms(period_ms)
        finally:
            self._running = False

    def start(self, period_ms=5):
        """Create and retain a task in the caller's running asyncio loop."""
        import asyncio
        self._check_open()
        if period_ms <= 0:
            raise ValueError("period_ms must be positive")
        if self._task is not None or self._running:
            raise RuntimeError("LVGL service loop is already running")
        self._task = asyncio.create_task(self.run(period_ms))
        return self._task

    def deinit(self):
        """Idempotently release this board, without deinitializing LVGL globally.

        Call outside an LVGL callback. Deletes input and display (including the
        display refresh timer/screens), then panel/IO/bus/LDO, PWM and reset.
        Any owned asyncio task is cancelled; await it in its owning application
        if cancellation completion matters. Caller-supplied I2C stays usable.
        """
        global _owner
        if self._closed:
            return
        if self._servicing:
            raise RuntimeError("deinit must run outside LVGL callbacks")
        self._closed = True
        error = None
        if self._task is not None:
            self._task.cancel()
            self._task = None
        # Try all resources even if one close fails. Turn the lamp off first.
        resources = []
        if self._pwm is not None:
            resources.append((self._pwm.duty_u16, (65535,)))
        if self.touch is not None:
            resources.append((self.touch.deinit, ()))
        if self.display is not None:
            resources.append((self.display.delete, ()))
        if self.panel is not None:
            resources.append((self.panel.deinit, ()))
        if self._pwm is not None:
            resources.append((self._pwm.deinit, ()))
        if self._backlight_pin is not None:
            resources.append((self._backlight_pin.init, (Pin.OUT,)))
            resources.append((self._backlight_pin.value, (1,)))
        if self._reset is not None:
            resources.append((self._reset.value, (0,)))
        if self._touch_reset is not None:
            resources.append((self._touch_reset.value, (0,)))
        if self._owns_i2c:
            resources.append((self.i2c.deinit, ()))
        for close, args in resources:
            try:
                close(*args)
            except Exception as caught:
                if error is None:
                    error = caught
        self.touch = None
        self.display = None
        self.panel = None
        self._pwm = None
        self._reset = None
        self._touch_reset = None
        self._backlight_pin = None
        self._draw_buffer = None
        self._draw_storage = None
        self._flush_cb = None
        if self._owns_i2c:
            self.i2c = None
        if _owner is self:
            _owner = None
        if error is not None:
            raise error

    def __enter__(self):
        self._check_open()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.deinit()
