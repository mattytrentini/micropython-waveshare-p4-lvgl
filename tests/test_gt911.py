"""Host tests for GT911 report decoding, acknowledgement and release transitions."""
import importlib.util
from pathlib import Path
import struct
import sys
import types
import unittest
from unittest.mock import patch


class Bus:
    def __init__(self):
        self.status = 0
        self.records = b""
        self.acks = 0
        self.fail_records = False
        self.record_reads = 0

    def readfrom_mem_into(self, address, register, buffer, *, addrsize):
        if register == 0x814E:
            buffer[0] = self.status
        elif register == 0x814F:
            self.record_reads += 1
            if self.fail_records:
                raise OSError("I2C transfer failed")
            buffer[:] = self.records
        else:
            raise AssertionError("unexpected register")

    def writeto_mem(self, address, register, data, *, addrsize):
        assert register == 0x814E and data == b"\x00"
        self.acks += 1
        self.status = 0


class TouchReports(unittest.TestCase):
    def setUp(self):
        self.now = 0
        clock = types.ModuleType("time")
        clock.ticks_ms = lambda: self.now
        clock.ticks_diff = lambda current, previous: current - previous
        source = Path(__file__).resolve().parents[1] / "python/waveshare_p4/gt911.py"
        spec = importlib.util.spec_from_file_location("gt911_test_source", source)
        module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"time": clock}):
            spec.loader.exec_module(module)
        self.bus = Bus()
        self.touch = module.GT911(self.bus)

    def report(self, *points):
        self.bus.records = b"".join(struct.pack("<BHHHB", *point, 0) for point in points)
        self.bus.status = 0x80 | len(points)

    def test_decode_multiple_contacts_and_explicit_release(self):
        self.report((15, 479, 799, 65535), (2, 0, 0, 1))
        self.assertEqual(self.touch.poll(), ((15, 479, 799, 65535), (2, 0, 0, 1)))
        self.report()
        self.assertEqual(self.touch.poll(), ())
        self.assertEqual(self.bus.acks, 2)

    def test_not_ready_retains_contact_until_stale_without_ack(self):
        self.report((3, 40, 70, 8))
        contact = self.touch.poll()
        self.now = 99
        self.assertEqual(self.touch.poll(), contact)
        self.assertEqual(self.bus.acks, 1)
        self.now = 100
        self.assertEqual(self.touch.poll(), ())
        self.assertEqual(self.bus.acks, 1)

    def test_excess_contacts_are_consumed_without_reading_out_of_bounds(self):
        self.report((1, 20, 30, 2))
        self.touch.poll()
        reads = self.bus.record_reads
        self.bus.status = 0x86
        self.assertEqual(self.touch.poll(), ())
        self.assertEqual(self.bus.record_reads, reads)
        self.assertEqual(self.bus.acks, 2)

    def test_failed_record_transfer_releases_previous_contact(self):
        self.report((1, 20, 30, 2))
        self.touch.poll()
        self.report((1, 21, 31, 2))
        self.bus.fail_records = True
        with self.assertRaises(OSError):
            self.touch.poll()
        self.assertEqual(self.touch.poll(), ())
        self.assertEqual(self.bus.acks, 2)


if __name__ == "__main__":
    unittest.main()
