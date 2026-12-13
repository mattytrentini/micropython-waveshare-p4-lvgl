"""Polling GT911 driver; shared I2C is borrowed, never reset or reconfigured.

poll() returns a tuple of (tracking_id, x, y, contact_size) records. A ready
frame is acknowledged even for zero or invalid contact counts. Between fresh
frames the last contacts are retained for stale_ms, then released. No IRQ,
reset GPIO, address strapping or configuration writes are performed.
"""

from time import ticks_diff, ticks_ms


class GT911:
    def __init__(self, i2c, *, address=0x5D, stale_ms=100):
        if address not in (0x5D, 0x14):
            raise ValueError("GT911 address must be 0x5D or 0x14")
        if stale_ms <= 0:
            raise ValueError("stale_ms must be positive")
        self.i2c = i2c
        self.address = address
        self.stale_ms = stale_ms
        self._status = bytearray(1)
        self._records = bytearray(40)
        view = memoryview(self._records)
        self._record_views = tuple(view[:n * 8] for n in range(1, 6))
        self._points = ()
        self._last_frame = ticks_ms()
        self._last_xy = (0, 0)
        self._tracking_id = None
        self._lv = None
        self.indev = None
        self._read_cb = None
        self.error = None
        self._closed = False

    def product_id(self):
        """Read the four-byte controller ID without altering its settings."""
        self._check_open()
        return self.i2c.readfrom_mem(self.address, 0x8140, 4, addrsize=16)

    def _check_open(self):
        if self._closed:
            raise RuntimeError("GT911 has been deinitialized")

    def poll(self):
        self._check_open()
        try:
            self.i2c.readfrom_mem_into(
                self.address, 0x814E, self._status, addrsize=16
            )
            now = ticks_ms()
            status = self._status[0]
            if not status & 0x80:
                if ticks_diff(now, self._last_frame) >= self.stale_ms:
                    self._points = ()
                return self._points
            count = status & 0x0F
            # The GT911 supports at most five records. Never read beyond them.
            points = []
            try:
                if 0 < count <= 5:
                    self.i2c.readfrom_mem_into(
                        self.address, 0x814F,
                        self._record_views[count - 1], addrsize=16
                    )
                    data = self._records
                    for offset in range(0, count * 8, 8):
                        points.append((
                            data[offset] & 0x0F,
                            data[offset + 1] | data[offset + 2] << 8,
                            data[offset + 3] | data[offset + 4] << 8,
                            data[offset + 5] | data[offset + 6] << 8,
                        ))
            finally:
                # Zero contacts is an explicit release; malformed counts are
                # also consumed and released rather than leaving status stuck.
                self.i2c.writeto_mem(self.address, 0x814E, b"\x00", addrsize=16)
            self._points = tuple(points)
            self._last_frame = now
            return self._points
        except OSError:
            self._points = ()
            raise

    def attach(self, display, *, width=480, height=800,
               swap_xy=False, invert_x=False, invert_y=False):
        """Register one LVGL pointer after its display exists.

        Transform order is swap, then mirror in the destination dimensions.
        The first contact is tracked by ID until released; the last position
        is retained on release. Out-of-range points are not reported pressed.
        Only the LVGL callback polls while attached; do not consume frames
        independently from poll() at the same time.
        I2C callback failures release the pointer and are retained in error;
        BoardDisplay.service() re-raises them outside LVGL's callback trap.
        """
        self._check_open()
        if self.indev is not None:
            raise RuntimeError("GT911 is already attached")
        if width <= 0 or height <= 0:
            raise ValueError("touch dimensions must be positive")
        try:
            import lvgl as lv
        except ImportError:
            raise ImportError("GT911.attach requires firmware with compiled lvgl")
        self._lv = lv
        self._width = width
        self._height = height
        self._swap_xy = swap_xy
        self._invert_x = invert_x
        self._invert_y = invert_y
        self._read_cb = self._read
        try:
            self.indev = lv.indev_create()
            if self.indev is None:
                raise MemoryError("LVGL input device allocation failed")
            self.indev.set_display(display)
            self.indev.set_type(lv.INDEV_TYPE.POINTER)
            self.indev.set_read_cb(self._read_cb)
        except BaseException:
            self.detach()
            raise
        return self.indev

    def _read(self, indev, data):
        data.point.x, data.point.y = self._last_xy
        data.state = self._lv.INDEV_STATE.RELEASED
        data.continue_reading = False
        try:
            points = self.poll()
        except OSError as error:
            self.error = error
            self._tracking_id = None
            return
        if not points:
            self._tracking_id = None
            return
        point = points[0]
        for candidate in points:
            if candidate[0] == self._tracking_id:
                point = candidate
                break
        tracking_id, x, y, _ = point
        if self._swap_xy:
            x, y = y, x
        if self._invert_x:
            x = self._width - 1 - x
        if self._invert_y:
            y = self._height - 1 - y
        if not (0 <= x < self._width and 0 <= y < self._height):
            self._tracking_id = None
            return
        self._tracking_id = tracking_id
        self._last_xy = (x, y)
        data.point.x = x
        data.point.y = y
        data.state = self._lv.INDEV_STATE.PRESSED

    def detach(self):
        """Remove only this input device, retaining the shared I2C bus."""
        if self.indev is not None:
            self.indev.delete()
            self.indev = None
        self._read_cb = None
        self._lv = None
        self._tracking_id = None
        self._points = ()

    def deinit(self):
        if not self._closed:
            self.detach()
            self._closed = True
