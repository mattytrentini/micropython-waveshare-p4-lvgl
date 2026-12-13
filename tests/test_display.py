"""Host lifecycle tests with simulated hardware and the real GT911 decoder."""
import gc
import importlib
from pathlib import Path
import struct
import sys
import types
import unittest
from unittest.mock import patch


class Bus:
    def __init__(self, events, *, address=0x5D, reset_address=0x14):
        self.events = events
        self.address = address
        self.reset_address = reset_address
        self.closed = False
        self.product_reads = []
        self.product_error = None
        self.report = None

    def scan(self):
        self.events.append(("scan", self.address))
        return [self.address] if self.address is not None else []

    def readfrom_mem(self, address, register, size, *, addrsize):
        self.events.append(("product_id", address))
        self.product_reads.append(address)
        if self.product_error is not None:
            raise self.product_error
        if address != self.address:
            raise OSError("no device at this address")
        assert (register, size, addrsize) == (0x8140, 4, 16)
        return b"911\x00"

    def readfrom_mem_into(self, address, register, buffer, *, addrsize):
        assert address == self.address and not self.closed
        if register == 0x814E:
            buffer[0] = 0x81 if self.report is not None else 0
        elif register == 0x814F:
            buffer[:] = struct.pack("<BHHHB", 1, *self.report, 1, 0)
        else:
            raise AssertionError("unexpected touch register")

    def writeto_mem(self, address, register, data, *, addrsize):
        assert address == self.address and register == 0x814E and data == b"\x00"
        self.report = None

    def deinit(self):
        self.closed = True
        self.events.append(("i2c_close",))


class DisplayLifecycle(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.buses = []
        self.pins = {}
        self.panels = []
        self.displays = []
        self.pwms = []
        self.now = 0
        self.owned_address = 0x5D
        fixture = self

        class Pin:
            OUT = 1

            def __init__(self, number, mode=None, *, value=None):
                self.number = number
                self.level = value
                fixture.pins[number] = self
                if value is not None:
                    self.value(value)

            def value(self, value):
                self.level = value
                fixture.events.append(("pin", self.number, value))
                if self.number == 23 and value == 1:
                    for bus in fixture.buses:
                        bus.address = bus.reset_address

            def init(self, mode):
                pass

        class PWM:
            def __init__(self, pin, *, freq, duty_u16):
                self.pin = pin
                self.duty = duty_u16
                self.closed = False
                fixture.pwms.append(self)

            def duty_u16(self, value):
                self.duty = value
                fixture.events.append(("duty", value))

            def deinit(self):
                self.closed = True

        class Panel:
            def __init__(self, **config):
                self.closed = False
                self.draw_error = None
                self.draws = []
                fixture.panels.append(self)

            def tx_param(self, command, data):
                pass

            def start(self):
                pass

            def draw_bitmap(self, *args):
                if self.draw_error:
                    raise self.draw_error
                self.draws.append(args)

            def deinit(self):
                self.closed = True

        class Display:
            def __init__(self, width, height):
                self.closed = False
                self.ready = 0
                fixture.displays.append(self)

            def set_default(self):
                pass

            def set_color_format(self, color_format):
                pass

            def set_buffers(self, *args):
                pass

            def set_flush_cb(self, callback):
                self.flush_cb = callback

            def flush_ready(self):
                self.ready += 1

            def delete(self):
                self.closed = True
                self.flush_cb = None

        class Input:
            def set_display(self, display):
                pass

            def set_type(self, input_type):
                pass

            def set_read_cb(self, callback):
                self.read_cb = callback

            def delete(self):
                self.read_cb = None

        def create_i2c(number, **kwargs):
            bus = Bus(self.events, address=self.owned_address,
                      reset_address=self.owned_address)
            self.buses.append(bus)
            return bus

        def sleep_ms(delay):
            self.events.append(("sleep", delay))
            self.now += delay

        clock = types.ModuleType("time")
        clock.sleep_ms = sleep_ms
        clock.ticks_ms = lambda: self.now
        clock.ticks_diff = lambda a, b: a - b
        lv = types.ModuleType("lvgl")
        lv.DRAW_BUF_STRIDE_ALIGN = lv.DRAW_BUF_ALIGN = 1
        lv.COLOR_FORMAT = types.SimpleNamespace(RGB565=1)
        lv.DISPLAY_RENDER_MODE = types.SimpleNamespace(PARTIAL=1)
        lv.INDEV_TYPE = types.SimpleNamespace(POINTER=1)
        lv.INDEV_STATE = types.SimpleNamespace(PRESSED=1, RELEASED=0)
        lv.is_initialized = lambda: True
        lv.display_create = Display
        lv.indev_create = Input
        lv.tick_inc = lambda elapsed: None
        lv.timer_handler = lambda: 5
        root = Path(__file__).resolve().parents[1] / "python/waveshare_p4"
        package = types.ModuleType("display_test_package")
        package.__path__ = [str(root)]
        modules = {
            "time": clock,
            "machine": types.SimpleNamespace(Pin=Pin, PWM=PWM, I2C=create_i2c),
            "uctypes": types.SimpleNamespace(addressof=lambda buffer: 0),
            "lvgl": lv,
            "_p4_dsi": types.SimpleNamespace(DSIPanel=Panel),
            "display_test_package": package,
        }
        self.modules_patch = patch.dict(sys.modules, modules)
        self.modules_patch.start()
        self.addCleanup(self.modules_patch.stop)
        self.base = importlib.import_module("display_test_package.display")
        self.seven = importlib.import_module("display_test_package.display7b")
        self.addCleanup(self.close_owner)

    def close_owner(self):
        if self.base._owner is not None:
            self.base._owner.deinit()

    def borrowed_bus(self, **kwargs):
        bus = Bus(self.events, **kwargs)
        self.buses.append(bus)
        return bus

    def read_pointer(self, board, x, y):
        board.i2c.report = (x, y)
        data = types.SimpleNamespace(point=types.SimpleNamespace(x=0, y=0))
        board.touch.indev.read_cb(None, data)
        self.assertEqual(data.state, board.touch._lv.INDEV_STATE.PRESSED)
        return data.point.x, data.point.y

    def test_reset_changes_address_before_detection_and_maps_native_touch(self):
        bus = self.borrowed_bus(address=0x5D, reset_address=0x14)
        board = self.seven.BoardDisplay7B(i2c=bus)
        self.assertEqual(bus.product_reads, [0x14])
        reset = self.events.index(("pin", 23, 0))
        self.assertEqual(self.events[reset:reset + 6], [
            ("pin", 23, 0), ("sleep", 10), ("pin", 23, 1),
            ("sleep", 100), ("scan", 0x14), ("product_id", 0x14),
        ])
        gc.collect()
        self.assertEqual(self.read_pointer(board, 10, 20), (1013, 579))
        self.assertEqual([e for e in self.events if e[:2] == ("pin", 23)],
                         [("pin", 23, 0), ("pin", 23, 1)])
        board.deinit()
        self.assertFalse(bus.closed)

    def test_primary_address_and_explicit_touch_transform(self):
        bus = self.borrowed_bus(reset_address=0x5D)
        board = self.seven.BoardDisplay7B(i2c=bus, invert_x=False, invert_y=False)
        self.assertEqual(bus.product_reads, [0x5D])
        self.assertEqual(self.read_pointer(board, 17, 25), (17, 25))

    def test_missing_touch_aborts_and_releases_owned_resources(self):
        self.owned_address = None
        with self.assertRaisesRegex(OSError, "GT911 not found"):
            self.seven.BoardDisplay7B()
        self.assertTrue(self.buses[0].closed)
        self.assertTrue(self.panels[0].closed)
        self.assertTrue(self.displays[0].closed)
        self.assertTrue(self.pwms[0].closed)
        self.assertEqual(self.pins[32].level, 1)
        # A failed 7B constructor must not strand the common DSI ownership.
        board = self.base.BoardDisplay(touch=False)
        board.deinit()

    def test_product_read_failure_is_not_retried_or_silenced(self):
        bus = self.borrowed_bus(reset_address=0x14)
        failure = OSError("product transfer failed")
        bus.product_error = failure
        with self.assertRaises(OSError) as caught:
            self.seven.BoardDisplay7B(i2c=bus)
        self.assertIs(caught.exception, failure)
        self.assertEqual(bus.product_reads, [0x14])
        self.assertFalse(bus.closed)
        self.assertTrue(self.panels[0].closed)
        self.assertTrue(self.displays[0].closed)
        self.assertEqual(self.pins[32].level, 1)

    def test_explicit_address_does_not_fallback_after_reset(self):
        bus = self.borrowed_bus(reset_address=0x14)
        with self.assertRaisesRegex(OSError, "no device"):
            self.seven.BoardDisplay7B(i2c=bus, touch_address=0x5D)
        self.assertEqual(bus.product_reads, [0x5D])
        self.assertNotIn(("scan", 0x14), self.events)

    def test_four_inch_touch_never_probes_or_resets_and_borrowed_bus_survives(self):
        bus = self.borrowed_bus(address=0x14)
        board = self.base.BoardDisplay(i2c=bus, touch_address=0x14)
        self.assertEqual(self.read_pointer(board, 40, 70), (40, 70))
        self.assertNotIn(23, self.pins)
        self.assertFalse(any(event[0] == "scan" for event in self.events))
        pwm = self.pwms[0]
        board.set_brightness(0)
        self.assertEqual(pwm.duty, 65535)
        board.set_brightness(100)
        self.assertEqual(pwm.duty, 0)
        board.deinit()
        board.deinit()
        self.assertEqual(pwm.duty, 65535)
        self.assertEqual(self.pins[26].level, 1)
        self.assertFalse(bus.closed)
        self.assertIs(board.i2c, bus)

    def test_owned_bus_closes_and_display_types_share_ownership(self):
        board = self.base.BoardDisplay()
        bus = board.i2c
        with self.assertRaisesRegex(RuntimeError, "deinit"):
            self.seven.BoardDisplay7B(touch=False)
        board.deinit()
        self.assertTrue(bus.closed)
        seven = self.seven.BoardDisplay7B(touch=False)
        self.assertNotIn(23, self.pins)
        seven.deinit()

    def test_flush_failure_acknowledges_buffer_and_service_reraises(self):
        board = self.seven.BoardDisplay7B(touch=False)
        failure = OSError("scanout failed")
        board.panel.draw_error = failure
        area = types.SimpleNamespace(x1=0, x2=1, y1=0, y2=0)
        pixels = types.SimpleNamespace(__dereference__=lambda size: b"\x00" * size)
        board.display.flush_cb(board.display, area, pixels)
        self.assertEqual(board.display.ready, 1)
        with self.assertRaises(OSError) as caught:
            board.service(1)
        self.assertIs(caught.exception, failure)


if __name__ == "__main__":
    unittest.main()
