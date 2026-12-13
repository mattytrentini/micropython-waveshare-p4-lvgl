# SPDX-License-Identifier: Apache-2.0
# Panel register data adapted from Waveshare's ESP32-P4-WIFI6-Touch-LCD-4.3 BSP:
# https://github.com/waveshareteam/Waveshare-ESP32-components/blob/
# 23a6012d5e87d27399cf90fb851cab3689e29159/bsp/
# esp32_p4_wifi6_touch_lcd_4_3/esp32_p4_wifi6_touch_lcd_4_3.c (lines 24-78).
# Changes: represent the complete C table as Python (command, bytes, delay_ms)
# tuples, with empty bytes for the two zero-length DCS commands.
# The accompanying LICENSE-ST7701 contains the upstream Apache-2.0 license.

INIT_COMMANDS = (
    (0xFF, b"\x77\x01\x00\x00\x13", 0),
    (0xEF, b"\x08", 0),
    (0xFF, b"\x77\x01\x00\x00\x10", 0),
    (0xC0, b"\x63\x00", 0),
    (0xC1, b"\x0D\x02", 0),
    (0xC2, b"\x17\x08", 0),
    (0xCC, b"\x10", 0),
    (0xB0, b"\x40\xC9\x94\x0E\x10\x05\x0B\x09\x08\x26\x04\x52\x10\x69\x6B\x69", 0),
    (0xB1, b"\x40\xD2\x98\x0C\x92\x07\x09\x08\x07\x25\x02\x0E\x0C\x6E\x78\x55", 0),
    (0xFF, b"\x77\x01\x00\x00\x11", 0),
    (0xB0, b"\x5D", 0),
    (0xB1, b"\x4E", 0),
    (0xB2, b"\x87", 0),
    (0xB3, b"\x80", 0),
    (0xB5, b"\x4E", 0),
    (0xB7, b"\x85", 0),
    (0xB8, b"\x21", 0),
    (0xB9, b"\x10\x1F", 0),
    (0xBB, b"\x03", 0),
    (0xBC, b"\x00", 0),
    (0xC1, b"\x78", 0),
    (0xC2, b"\x78", 0),
    (0xD0, b"\x88", 0),
    (0xE0, b"\x00\x3A\x02", 0),
    (0xE1, b"\x04\xA0\x00\xA0\x05\xA0\x00\xA0\x00\x40\x40", 0),
    (0xE2, b"\x30\x00\x40\x40\x32\xA0\x00\xA0\x00\xA0\x00\xA0\x00", 0),
    (0xE3, b"\x00\x00\x33\x33", 0),
    (0xE4, b"\x44\x44", 0),
    (0xE5, b"\x09\x2E\xA0\xA0\x0B\x30\xA0\xA0\x05\x2A\xA0\xA0\x07\x2C\xA0\xA0", 0),
    (0xE6, b"\x00\x00\x33\x33", 0),
    (0xE7, b"\x44\x44", 0),
    (0xE8, b"\x08\x2D\xA0\xA0\x0A\x2F\xA0\xA0\x04\x29\xA0\xA0\x06\x2B\xA0\xA0", 0),
    (0xEB, b"\x00\x00\x4E\x4E\x00\x00\x00", 0),
    (0xEC, b"\x08\x01", 0),
    (0xED, b"\xB0\x2B\x98\xA4\x56\x7F\xFF\xFF\xFF\xFF\xF7\x65\x4A\x89\xB2\x0B", 0),
    (0xEF, b"\x08\x08\x08\x45\x3F\x54", 0),
    (0xFF, b"\x77\x01\x00\x00\x00", 0),
    (0x11, b"", 120),
    (0x29, b"", 0),
)
