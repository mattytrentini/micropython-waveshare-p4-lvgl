# LVGL on Waveshare ESP32-P4 touch displays

An external native/Python integration for the 4.3-inch 480 × 800 ST7701 and
7B 1024 × 600 EK79007 MIPI-DSI panels with GT911 touchscreens. No camera or
audio driver is included. The new 7B stock board definition remains independent
of this repository: it contains no LVGL settings or peripheral drivers.

## Architecture

- Firmware contains `lvgl` and the small `_p4_dsi.DSIPanel` native transport.
- `manifest.py` uses upstream MicroPython's `c_module()` support to build both
  modules. MicroPython core is unchanged; required Lottie dependency fixes are
  recorded in `patches/`.
- The `waveshare_p4` Python package is **not frozen**. Install/update its panel
  commands, backlight control, touch driver, and cooperative LVGL loop with mip.
- LVGL callbacks run on MicroPython's VM thread. There is no Python callback from
  a FreeRTOS worker, hardware interrupt, or background LVGL tick timer.

The native transport uses ESP-IDF's DSI/DBI/DPI APIs, one RGB565 PSRAM scanout
framebuffer, and synchronous CPU copies from LVGL's partial draw buffer.
`flush_ready()` is called only after that copy completes. DMA2D acceleration is
not enabled. Single-buffer scanout can tear; this is not a tear-free driver.

## Source layout and pins

Use a MicroPython checkout that includes both this board definition and
`c_module()` (merged in MicroPython PR18229). The local integration checkout is
based on commit `3df4ca39122160380cc62d769205043a6b890484`, with optional LVGL
board-variant files added in that checkout.

Place [this separate repository](https://github.com/mattytrentini/micropython-waveshare-p4-lvgl)
at `user_modules/p4_lvgl` inside that checkout. The `waveshare-p4-lvgl` branch
of [the MicroPython fork](https://github.com/mattytrentini/micropython/tree/waveshare-p4-lvgl)
pins it as a submodule. This also makes the dependencies visible inside mpbuild's Docker mount.
Initialize its submodules before building:

```sh
git submodule update --init --recursive user_modules/p4_lvgl
```

On a **fresh checkout**, apply the two recorded fixes once (the current working
checkout already has them applied):

```sh
git -C user_modules/p4_lvgl/lv_binding_micropython apply ../patches/binding-multidimensional-arrays.patch
git -C user_modules/p4_lvgl/lv_binding_micropython/lvgl apply ../../patches/lvgl-lottie-class.patch
```

They correct the generator's conversion of fixed multidimensional arrays
(needed by LVGL matrices) and add the missing public `lv_lottie_class`
declaration. The array converter validates dimensions and allocates one
contiguous C array, without allocating/copying temporary C rows.

Pinned dependencies, not floating branches:

| Dependency | Commit | License |
| --- | --- | --- |
| andrewleech/lv_binding_micropython | `d52651e4850c1945ba4a2a6c40d1690ff468f6c5` | MIT |
| lvgl/lvgl, via binding | `8b08c0e28eb67039adbcf0d2a42fd4b12129a95b` | MIT |
| eliben/pycparser, build-time only | `3cf6bf5eb16f5eadd4a058e41596145c407a79ad` | BSD-3-Clause |
| ThorVG, bundled in the pinned LVGL source | 0.15.3 | MIT |

The pinned LVGL version identifies as **9.6.0-dev**. This is not a stable LVGL
release. Keep the binding and its LVGL gitlink together.

The external `lv_conf.h` enables Lottie, ThorVG, and their vector/matrix/float
prerequisites without editing the pinned configuration. ThorVG's C++ sources
build once as a separate static library with IDF's compiler settings. Its
internal malloc/zalloc/realloc/free and **strdup** calls use the native heap:
C++ owners are outside MicroPython's traced heap and cannot safely own GC-backed
arrays or strings. String-copy allocation must match the native free too.
LVGL widgets continue using the binding's GC allocator.

`micropython.cmake` also invalidates the pinned binding's truncated generator
output on CMake reconfiguration. `native/runtime.c` wraps the ESP32 port's
`gc_sweep_all` call to deinitialize LVGL/ThorVG **before** the GC sweep, while
widget buffers and Python callbacks still exist. VM startup clears retained
binding roots through the otherwise-unused `MICROPY_PORT_INIT_FUNC` hook.
Renderer teardown must not run from a GC finalizer.

The LVGL profile uses a **32 KiB VM task stack** rather than the port's default
16 KiB: ThorVG's RLE rasterizer alone has a 16 KiB local scratch buffer.
ThorVG uses the VM thread only; no background renderer or Python ISR callback.

## Build

From the MicroPython checkout root, with Docker and mpbuild installed, first
build the pinned SDK container:

```sh
docker build -t p4-lvgl-idf:5.5.2-cm2.4.11 -f user_modules/p4_lvgl/Dockerfile.idf552 user_modules/p4_lvgl
```

The SDK remains ESP-IDF 5.5.2; only its dependency manager is updated from 2.4.2
to 2.4.11. The older manager evaluates Kconfig conditions from unselected
ESP-Hosted versions and fails even though this port pins 2.7.0
([upstream issue](https://github.com/espressif/esp-hosted-mcu/issues/257)).
Keep that build-tool fix outside board definitions. This container is for the
4.3-inch integration below; use ESP-IDF 5.5.5 for the 7B as described next:

```sh
mpbuild build WAVESHARE_ESP32_P4_WIFI6_TOUCH_LCD_43 LVGL --build-container p4-lvgl-idf:5.5.2-cm2.4.11
```

`LVGL` targets **Rev1.x silicon**, including the connected v1.3 chip, with
200 MHz PSRAM. `LVGL_REV3` selects Rev3.x/250 MHz PSRAM; it is a different
silicon target, not a PCB revision. Check the chip with esptool before choosing.

The result is:

```
ports/esp32/build-WAVESHARE_ESP32_P4_WIFI6_TOUCH_LCD_43-LVGL/firmware.bin
```

Use `mpbuild rebuild ... --build-container p4-lvgl-idf:5.5.2-cm2.4.11` when switching
SDK versions. Do not reuse a CMake build directory across SDK installations.
On the 4.3-inch v1.3 board, ESP-IDF 5.5.5 compiled and ran the LCD path, but a
BLE activation check crashed in `nimble_reset_gatts_bss`. Keep ESP-IDF 5.5.2
for that earlier-silicon integration. This does not establish behavior on the
7B's newer v3.2 chip.

### Seven-inch 7B (SKU 32510)

The upstream-candidate board is
`ports/esp32/boards/WAVESHARE_ESP32_P4_WIFI6_TOUCH_LCD_7B`. Its default targets
**Rev3.x** silicon, matching Waveshare's current revision profiles; `REV1`
targets earlier silicon including v1.3. Screen/PCB revisions do not identify
silicon. Check the P4 with `esptool --chip esp32p4 --port PORT chip-id`.

Use **ESP-IDF 5.5.5** for the 7B v3.2 chip. ESP-IDF 5.5.2 images compiled with
valid revision headers but reset before the MicroPython REPL on this hardware.
See [Espressif's v3.2 compatibility advisory](https://documentation.espressif.com/AR2026-004_Compatibility_Advisory_for_ESP32-P4_Chip_Revision_v3.2_EN.html).
The 5.5.5 container includes a sufficiently recent dependency manager and does
not need `Dockerfile.idf552`.

Stock builds, with no GUI or external-module dependencies:

```sh
mpbuild build WAVESHARE_ESP32_P4_WIFI6_TOUCH_LCD_7B --build-container espressif/idf:v5.5.5
mpbuild build WAVESHARE_ESP32_P4_WIFI6_TOUCH_LCD_7B REV1 --build-container espressif/idf:v5.5.5
```

For the demo, register the separate external LVGL overlay once, from the
MicroPython checkout root. The local symlink makes it discoverable by mpbuild;
**neither this symlink nor the overlay belongs in the upstream board PR**:

```sh
ln -s ../../../user_modules/p4_lvgl/boards/WAVESHARE_ESP32_P4_WIFI6_TOUCH_LCD_7B_LVGL ports/esp32/boards/WAVESHARE_ESP32_P4_WIFI6_TOUCH_LCD_7B_LVGL
mpbuild build WAVESHARE_ESP32_P4_WIFI6_TOUCH_LCD_7B_LVGL --build-container espressif/idf:v5.5.5
```

Add `REV1` after the board name for earlier silicon. Output is under
`ports/esp32/build-WAVESHARE_ESP32_P4_WIFI6_TOUCH_LCD_7B_LVGL/` (or the
`-REV1` directory). The overlay reuses the stock board configuration and only
adds the external native modules and larger application partition. No changes
to MicroPython core or the stock board are needed.

The 7B has LCD reset GPIO33, inverted backlight GPIO32 and GT911 reset GPIO23.
It uses I2C7/8, resetting touch before detecting address `0x5D` or `0x14`; no
interrupt pin is driven. `BoardDisplay7B` exposes native 1024 × 600 geometry
and defaults to inverting both touch axes to map the GT911 frame into the panel
frame. The example then applies LVGL's 180-degree rotation, matching the
vendor's current mounted-display orientation. Rotation 0 is also supported.

Panel settings follow the pinned
[Waveshare BSP](https://github.com/waveshareteam/waveshare_boards/tree/ea1460dd27fbe620810666b599d283141ce2b08b/boards/esp32_p4_wifi6_touch_lcd_7b):
two lanes at 1000 Mbps, RGB565, horizontal sync/back/front 10/160/160 and
vertical 1/23/12. Like the vendor's ESP-IDF path, `_p4_dsi` passes the requested
52 MHz pixel clock to IDF. IDF 5.5.2's integer divider produces 60 MHz from its
240 MHz source; the transport logs the requested and actual clocks rather
than silently rejecting or changing the vendor request. The 4.3-inch 30 MHz
setting remains exact.

See [examples/README.md](examples/README.md) for the clinical/Lottie and keyboard
launchers. Stock and LVGL profiles have been boot-tested on a 7B with ESP32-P4
v3.2 using ESP-IDF 5.5.5. The stock profile's 30 MiB filesystem and default I2C
pins were checked independently. The clinical demo's upright display, animation,
physical touch alignment and Stop behavior are confirmed at 180 degrees, with
automatic startup after reset. Native pixel regressions cover rectangular
RGB565 tiles at 90/180/270 degrees; workflow, animation/reset and keyboard-event
checks also pass. Radio, audio and SD-card operation have not been tested on
this board; the earlier 4.3-inch measurements below do not establish 7B performance.

## Flash and partition warning

**Back up user files first.** This profile reserves the first **4 MiB** of flash
for system data/application, leaving **28 MiB** for MicroPython's filesystem.
The application partition itself is `0x3f0000` bytes at `0x10000`. The filesystem
therefore moves from the base firmware's `0x200000` to `0x400000`.
Do not assume files survive switching between these partition layouts.

After backing up, erase the P4 and flash the combined image at **0x2000**:

```sh
esptool --chip esp32p4 --port /dev/ttyACM0 erase-flash
esptool --chip esp32p4 --port /dev/ttyACM0 write-flash 0x2000 ports/esp32/build-WAVESHARE_ESP32_P4_WIFI6_TOUCH_LCD_43-LVGL/firmware.bin
```

Use the USB-to-UART connector. This does not flash the C6 coprocessor. The C6
must already have compatible ESP-Hosted firmware for Wi-Fi/BLE.

## Install the Python package

Install the package from GitHub using mpremote's host-side networking; board
Wi-Fi is unnecessary:

```sh
mpremote connect /dev/ttyACM0 mip install github:mattytrentini/micropython-waveshare-p4-lvgl
```

For local development, run a local HTTP server from the MicroPython root in
one terminal:

```sh
python3 -m http.server 8765 --bind 127.0.0.1 --directory user_modules/p4_lvgl
```

In another terminal, install the package:

```sh
mpremote connect /dev/ttyACM0 mip install http://127.0.0.1:8765/package.json
```

The basic `examples/demo.py` and package-level `init()` target the **4.3-inch**
board, not the 7B. On the 7B use `BoardDisplay7B` and the explicit 7B application
launchers in [examples/README.md](examples/README.md).

Stop the HTTP server after a local installation. Device-side `mip.install`
needs a URL reachable by the board; the host's `127.0.0.1` is not that address.

## API and ownership

For the **4.3-inch** board:

```python
import asyncio
from waveshare_p4 import init

board = init(brightness=50)
try:
    asyncio.run(board.run())
finally:
    board.deinit()
```

`init()` returns a `BoardDisplay` with `display` (LVGL display), `panel` (native
transport), and `touch` (GT911). The default is portrait 480 × 800, touch enabled
at I2C address `0x5D`, and 50% backlight. Pass `touch=False` for display-only use.
`swap_xy`, `invert_x`, and `invert_y` allow explicit touch-coordinate transforms.

For the **7B**, construct its hardware profile explicitly:

```python
import asyncio
from waveshare_p4.display7b import BoardDisplay7B

board = BoardDisplay7B(brightness=50)
try:
    asyncio.run(board.run())
finally:
    board.deinit()
```

The servicing and ownership APIs are shared by both profiles:

- `service()` advances wrap-safe wall-clock ticks and runs LVGL's timer handler.
  Call it regularly from the VM, or use `await board.run(period_ms=5)`.
- `board.start()` creates/retains a task in the caller's asyncio loop. Do not
  run a second LVGL handler or tick source concurrently.
- `set_brightness(percent)` accepts 0–100.
- `deinit()` is idempotent. It releases input/display, transport, PWM/reset and
  owned I2C resources. A supplied `i2c=` bus is borrowed and remains usable.
- Delete application-created LVGL timers before `deinit()`. Do not deinitialize
  the board from within an LVGL callback. Cleanup must surround `asyncio.run`,
  so CTRL-C during the event loop's I/O wait also releases the hardware.
- `GT911` can be imported independently from `waveshare_p4.gt911` without LVGL.
  It polls without driving unverified reset/interrupt pins, acknowledges fresh
  reports, supports up to five contacts, and releases stale contact state after
  100 ms without a fresh report. `poll()` returns `(id, x, y, size)` tuples.

Native `DSIPanel` is a transport, not a panel-controller driver. It owns DPHY LDO3, DSI
bus, DBI command IO and DPI panel; Python owns reset/backlight/register setup.
`tx_param(command, data=b"")` accepts up to 16 parameter bytes.
`draw_bitmap(x0, y0, x1, y1, buffer)` uses exclusive end coordinates and requires
a started panel and a contiguous RGB565 buffer. The source buffer is not retained.
Only one native DSI panel can be live at once. Call `deinit()` deterministically;
its GC finalizer also releases transport resources on soft reset.

## Application examples

See [examples/README.md](examples/README.md) for the standalone 800 × 480
clinical-style workflow demo: eight individually enableable actions, an
always-available red Stop button, and example-local landscape rotation.
These are filesystem applications, not board-definition or frozen-driver code.

## Verification

Run host-side GT911 boundary/transition tests from this repository:

```sh
python3 -m unittest discover -s tests -v
```

With the package installed on a connected **4.3-inch** board, exercise an open
display across a real soft reset and check that LVGL starts with fresh state:

```sh
python3 tests/check_soft_reset.py /dev/ttyACM0
```

`examples/smoke.py` exercises real LVGL rendering/flush callbacks, timer callbacks,
event callbacks, and deterministic tick advancement on the board. It also shows
color bars; inspect their colors/geometry rather than treating callback counts as
proof of correct pixels. `examples/demo.py` exercises physical touch and the
asyncio service loop. `examples/touch_probe.py` reports raw touch coordinates.

Verified on the connected ESP32-P4 v1.3:

- ESP-IDF 5.5.2 firmware boots with MicroPython 1.30.0-preview and LVGL 9.6.0-dev.
- mip installation succeeds over the host's HTTP connection.
- The smoke records 200 ms of ticks, 20 timer callbacks, 20 event callbacks,
  and 24 display flushes.
- The real soft-reset regression passes with an intentionally open display.
- Three native GC-finalizer/reopen cycles and idempotent deinitialization pass.
- A borrowed I2C bus remains usable after display shutdown.
- The asyncio service advances ticks, cancels cleanly, and permits panel reopen.
- Wi-Fi scanning and BLE activation pass; the C6 firmware was not changed.
- The user confirmed readable/upright demo output, advancing timer text, and
  working button taps. The GT911 identifies as `b'911\x00'` at `0x5D`.
- The VFS partition reports offset `0x400000`, size 29,360,128 bytes (28 MiB).
- The Lottie smoke verifies changing native pixels, looping, forced-GC survival,
  Stop/pixel freezing, nested matrix conversion and idempotent destruction.
- The live-Lottie soft-reset check passes with an intentionally open animation.
- Five application create/destroy/GC cycles report identical native free memory
  (33,935,251 bytes after each cycle).
- The small 128 × 128 demo records 75 native frame changes in 3004 ms, with a
  maximum observed service call of 14,963 microseconds. This is a small-asset
  measurement, not a general Lottie performance guarantee.

The deployed Lottie-enabled combined image is 3,270,576 bytes; SHA-256:
`13ee93e1068d406f6cd5966b9f4f60fa1ee4798b0add58e989b235afb0387011`.

Camera, audio, SD-card interaction, Rev3 hardware, and simultaneous teardown
with other DW-GDMA clients are not verified by this integration.
The `LVGL_REV3` profile also builds with ESP-IDF 5.5.2; its image header targets
v3.0–v3.99. It was not flashed onto the incompatible v1.3 board.

## Licenses

Original integration, native transport and Python touch/control code: **MIT**
(`LICENSE`). The ST7701 register table is adapted from Waveshare's Apache-2.0
BSP; `st7701.py` records its source commit and changes, and
`python/waveshare_p4/LICENSE-ST7701` carries the full **Apache-2.0** license.
The EK79007 initialization data is adapted from Espressif's **Apache-2.0**
driver; `ek79007.py` records the pinned source and changes, and
`python/waveshare_p4/LICENSE-EK79007` carries its license. The package manifest
installs both controller notices. Dependency licenses remain in their
respective submodules; see the table above.
