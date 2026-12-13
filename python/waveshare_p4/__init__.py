"""External board package; LVGL and _p4_dsi must already be in firmware.

Importing this package or waveshare_p4.gt911 does not initialize a display or
require either native graphics module. init() lazily imports BoardDisplay.
"""

__version__ = "0.1.0"


def init(**kwargs):
    """Return a waveshare_p4.display.BoardDisplay; service it cooperatively."""
    from .display import BoardDisplay
    return BoardDisplay(**kwargs)
