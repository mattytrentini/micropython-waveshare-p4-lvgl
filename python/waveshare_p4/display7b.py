"""Native-landscape 1024x600 EK79007/GT911 support for Waveshare's 7B.

Requires compiled lvgl and _p4_dsi, just like BoardDisplay. The display stays
at LVGL rotation 0; applications may rotate it and their flush implementation.
The GT911 native frame is half a turn from the panel, so both touch axes are
inverted by default. Explicit invert_x/invert_y override that mapping.

GPIO32 backlight is active low (vendor BSP LEDC output_invert=1), LCD reset
is GPIO33, touch reset GPIO23, I2C SDA7/SCL8; touch INT is not connected.
"""

from machine import Pin
from time import sleep_ms

from .display import BoardDisplay
from .ek79007 import INIT_COMMANDS
from .gt911 import GT911


class BoardDisplay7B(BoardDisplay):
    """Use BoardDisplay's lifecycle; touch_address=None detects 0x5D or 0x14.

    Reset touch once before detection, then read its product ID through GT911.
    Missing touch is an initialization error; pass touch=False to omit it.
    Caller-supplied I2C remains borrowed and is never reconfigured or closed.
    """

    WIDTH = 1024
    HEIGHT = 600
    _BACKLIGHT_PIN = 32
    _RESET_PIN = 33
    _RESET_SETTLE_MS = 20
    _TOUCH_ADDRESS = None
    _TOUCH_INVERT_X = True
    _TOUCH_INVERT_Y = True
    # Vendor board manager, not the generic EK79007 900-Mbps bus macro:
    # https://github.com/waveshareteam/waveshare_boards/blob/
    # ea1460dd27fbe620810666b599d283141ce2b08b/boards/
    # esp32_p4_wifi6_touch_lcd_7b/board_peripherals.yaml
    # Timings are in the adjacent board_devices.yaml. IDF 5.5's integer DPI
    # divider turns the requested 52 MHz into 60 MHz; _p4_dsi reports this.
    _PANEL_CONFIG = dict(
        hsync=10, hbp=160, hfp=160, vsync=1, vbp=23, vfp=12,
        lanes=2, lane_rate=1000, pixel_clock=52000000,
        ldo_channel=3, ldo_mv=2500,
    )

    def _init_panel(self):
        # Unlike ST7701, EK79007 needs no COLMOD/MADCTL preamble for RGB565.
        self._send_commands(INIT_COMMANDS)

    def _create_touch(self, address):
        # INT is unconnected: reset may change the latched I2C address. Do not
        # let the peripheral driver reset again after identifying the address.
        self._touch_reset = Pin(23, Pin.OUT, value=0)
        sleep_ms(10)
        self._touch_reset.value(1)
        sleep_ms(100)
        if address is None:
            addresses = self.i2c.scan()
            if 0x5D in addresses:
                address = 0x5D
            elif 0x14 in addresses:
                address = 0x14
            else:
                raise OSError("GT911 not found at 0x5D or 0x14 after reset")
        return GT911(self.i2c, address=address)
