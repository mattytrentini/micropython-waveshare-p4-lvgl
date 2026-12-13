# SPDX-FileCopyrightText: 2023-2024 Espressif Systems (Shanghai) CO LTD
# SPDX-License-Identifier: Apache-2.0
# Adapted from esp_lcd_ek79007.c, panel_ek79007_send_init_cmds and
# vendor_specific_init_default at revision c8c4726501e13849b785f2cb9ae55ec1266b44dc:
# https://github.com/espressif/esp-iot-solution/blob/
# c8c4726501e13849b785f2cb9ae55ec1266b44dc/components/display/lcd/
# esp_lcd_ek79007/esp_lcd_ek79007.c
# Changes: Python (command, bytes, delay_ms) tuples, including the two-lane
# B2 preamble, with empty bytes for the zero-parameter sleep-out command.
# The accompanying LICENSE-EK79007 contains the upstream Apache-2.0 license.

INIT_COMMANDS = (
    (0xB2, b"\x10", 0),  # Two DSI lanes.
    (0x80, b"\x8B", 0),
    (0x81, b"\x78", 0),
    (0x82, b"\x84", 0),
    (0x83, b"\x88", 0),
    (0x84, b"\xA8", 0),
    (0x85, b"\xE3", 0),
    (0x86, b"\x88", 0),
    (0x11, b"", 120),
)
