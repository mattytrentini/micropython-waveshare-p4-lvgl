# LVGL examples

These applications run from the MicroPython filesystem; they are not frozen into
firmware and are not part of the board definition. Install the `waveshare_p4`
package and compatible LVGL-enabled firmware first (see the repository README).

## Clinical-style workflow demo

`clinical_ui.py` is a full-screen landscape view inspired by the supplied
OvaReady reference image. `clinical_demo.py` supplies the landscape adapter and
a click-to-advance demonstration. `clinical_lottie.py` adds a real native LVGL
Lottie animation in the right-hand panel. There is no medical equipment control,
sensor integration, real workflow state machine, or hardware emergency-stop
function. Sample telemetry is visibly marked as demonstration data.

Features:

- All eight numbered workflow actions remain visible in two columns/four rows.
- Purple active/enabled actions, gray disabled actions, and explicit state labels.
- Independent enabled/disabled states, with guarded callbacks even if a caller
  sends a synthetic LVGL click directly to a disabled button.
- Instructions and estimated-time panel; sample temperature/door/hatch footer.
- Original 128 × 128 purple breathing ring and teal orbiting dot, rendered from
  external Lottie JSON by ThorVG. No pre-rendered image sequence or fake timer.
- Large red Stop button which stays enabled when workflow actions are disabled.
- Initial state: only Cartridge Self-Test enabled. The demonstration advances one
  action per click. Stop disables all eight actions and pauses the animation;
  completing step 8 also pauses it. Restart the demo to reset.

### Install and run

From this external repository's root:

```sh
mpremote connect /dev/ttyACM0 fs cp examples/clinical_ui.py :clinical_ui.py
mpremote connect /dev/ttyACM0 fs cp examples/clinical_demo.py :clinical_demo.py
mpremote connect /dev/ttyACM0 fs cp examples/clinical_lottie.py :clinical_lottie.py
mpremote connect /dev/ttyACM0 fs cp examples/assets/activity.json :clinical_activity.json
mpremote connect /dev/ttyACM0 exec "import clinical_demo; clinical_demo.main()"
```

CTRL-C exits and releases the display/touch resources. The commands above do
not enable automatic startup. To start the demo on every boot, also install
the entry point as `main.py`, then reset:

```sh
mpremote connect /dev/ttyACM0 fs cp examples/clinical_main.py :main.py
mpremote connect /dev/ttyACM0 reset
```

This leaves `boot.py` unchanged. To disable automatic startup:

```sh
mpremote connect /dev/ttyACM0 fs rm :main.py
mpremote connect /dev/ttyACM0 reset
```

### Seven-inch 7B

Use the 7B external LVGL firmware profile described in the root README, then
install its `waveshare_p4` package. From this repository's root, select the
actual P4 serial port rather than assuming `/dev/ttyACM0` identifies it:

```sh
PORT=/dev/serial/by-id/YOUR_P4_ADAPTER
mpremote connect "$PORT" fs cp examples/clinical_ui.py :clinical_ui.py
mpremote connect "$PORT" fs cp examples/clinical_demo.py :clinical_demo.py
mpremote connect "$PORT" fs cp examples/clinical_lottie.py :clinical_lottie.py
mpremote connect "$PORT" fs cp examples/clinical_demo_7b.py :clinical_demo_7b.py
mpremote connect "$PORT" fs cp examples/assets/activity.json :clinical_activity.json
mpremote connect "$PORT" exec "import clinical_demo_7b; clinical_demo_7b.main()"
```

`ClinicalDemo7B` fills the 1024 × 600 display, with approximately 20-pixel outer
side margins, larger workflow/Stop buttons and 24-pixel workflow titles.
Widget geometry adapts to the display; rendered pixels are not stretched.
The eight actions and Stop behavior are unchanged. The Lottie asset remains
128 × 128, centered in the larger instruction panel. The original 800 × 480
geometry is retained on the 4.3-inch board. Default rotation is 180 degrees, matching the
vendor's mounted orientation; pass `rotation=0` for native panel orientation.
The driver first maps GT911 coordinates into the panel frame; LVGL then applies
the display rotation. Do not add another application touch-axis inversion.

To enable 7B autostart, explicitly copy its entry point (not the 4.3-inch one):

```sh
mpremote connect "$PORT" fs cp examples/clinical_main_7b.py :main.py
mpremote connect "$PORT" reset
```

For the full-width keyboard, also copy both keyboard files and run:

```sh
mpremote connect "$PORT" fs cp examples/keyboard_demo.py :keyboard_demo.py
mpremote connect "$PORT" fs cp examples/keyboard_demo_7b.py :keyboard_demo_7b.py
mpremote connect "$PORT" exec "import keyboard_demo_7b; keyboard_demo_7b.main()"
```

The keyboard is 1024 × 400 pixels; its user-ID field remains single-line and
limited to 32 characters. These commands do not change autostart unless the
explicit `clinical_main_7b.py` copy is performed. The clinical demo's upright
rendering, physical touch alignment, animation and Stop behavior are confirmed
on the 7B at 180 degrees. Automatic startup after reset and native keyboard
events are also checked; physical keyboard taps and animation frame rate have
not been independently measured.

The native rotation regression checks every RGB565 pixel in wide and tall
rectangles at 90/180/270 degrees, without initializing display hardware:

```sh
mpremote connect "$PORT" run tests/rotation_smoke.py
```

### Lottie asset and memory

This example requires the Lottie-enabled firmware described in the root README,
including its two recorded dependency patches. mip/Python files alone cannot
enable the native renderer. Missing native support or a missing asset is an
explicit error, not a fallback animation.

`assets/activity.json` is original MIT-licensed vector artwork: three shape
layers, 60 frames at 25 fps, repeating every **2400 ms**. The helper corrects
the pinned widget's hard-coded 60 fps duration to match the asset. It is
demo-specific; alternate paths must contain the same frame-count/rate format.

The 128 × 128 ARGB8888 premultiplied pixel buffer uses **65,536 bytes** plus
31 bytes alignment slack. ThorVG additionally needs native working memory,
and JSON bytes are retained while the widget exists. `ActivityAnimation`
deletes the native widget before releasing its buffers; `ClinicalDemo.deinit()`
does this before closing the display. `app.animation.state()` reports the
native frame, elapsed time, duration and paused state.

The panel reserves a 128 × 128 `view.animation_parent` container, leaving a
short title and three instruction lines. A custom controller can create an
`ActivityAnimation` there and call `pause()` when appropriate. The view alone
does not pause animations or issue equipment commands.

### Orientation

The native panel remains 480 × 800. The example-local `LandscapeDisplay` sets
LVGL's logical display to 800 × 480, rotates each RGB565 partial flush using the
compiled `lv.draw_sw_rotate()`, and sends the rotated rectangle through the
existing native transport. The additional scratch buffer is 38,400 bytes plus
alignment overhead, reused across flushes. There is no per-pixel Python loop.

The default rotation is 90 degrees. For the other landscape orientation:

```sh
mpremote connect /dev/ttyACM0 exec "import clinical_demo; clinical_demo.main(rotation=270)"
```

GT911 continues reporting physical 480 × 800 coordinates; LVGL transforms them
according to display rotation. Do not also swap or invert axes in the touch
driver. The adapter deliberately supports only the two landscape orientations
and relies on the installed driver's RGB565/partial-buffer/stride-align-1 setup.
This remains single-buffer scanout: rotation does not add tear-free rendering.

### Connecting a real application controller

Import `WorkflowView` without the demonstration controller. Create it after
initializing an 800 × 480 LVGL display, retain it, and supply event callbacks:

```python
from clinical_ui import WorkflowView

view = WorkflowView(on_step=controller.request_step,
                    on_stop=controller.request_stop)
```

The controller methods are your application's integration points, not library
functions. `on_step(step)` receives a 1-based action number; `on_stop()` has no
arguments. The view alone does not advance state or issue equipment commands.

Update the view from the same MicroPython VM/LVGL service context:

```python
view.set_enabled_steps((2, 3))   # Enable exactly these actions, disable the rest.
view.set_active_step(2)         # Highlight only; does not enable the action.
view.set_status("Preparing cartridge")
view.set_instructions("Prime cartridge", "Controller-provided\ninstructions", "2 minutes")
view.set_telemetry("36.8", "Closed", "Locked")
```

`set_active_step(None)` clears the highlight. `set_stopped()` disables workflow
actions and leaves Stop enabled; this is a display operation, not a safety
interlock. A real controller must implement its own stop behavior and publish
its resulting state. `buttons[step - 1]` and `stop_button` are available for
additional application-specific LVGL styling. Use valid step IDs 1 through 8.

The instructions panel is intentionally non-scrolling: use short, explicit
lines (roughly 22 characters, up to three lines). The title accommodates two
16-pixel-font lines. Long status or instruction text clips rather than scrolls.

### Verification

The connected ESP32-P4 v1.3 passes the real-device LVGL regression smoke:

```sh
mpremote connect /dev/ttyACM0 run tests/clinical_smoke.py
mpremote connect /dev/ttyACM0 run tests/lottie_smoke.py
python3 tests/check_lottie_reset.py /dev/ttyACM0
```

It covers both 90/270-degree display flush paths, all eight action transitions,
rejection of programmatically clicked disabled actions, and Stop before
progression and after completion.
The Lottie smoke checks changing native pixel contents, looping across a full
cycle, repeated garbage collections, and freezing both frame and pixels on
Stop. It also checks nested matrix conversion and dimension errors. The reset
check leaves a live native animation in one VM, then requires fresh animated
pixels in the next VM.

The user confirmed the 90-degree landscape layout, physical touch alignment,
right-panel animation and Stop behavior. The earlier static demo's live console
recorded all eight step requests followed by repeated Stop requests; its
800 × 480 preview was captured from LVGL on the board before adding Lottie,
not drawn separately on the host. The 270-degree orientation has automated
render/flush coverage only; physical touch was confirmed at 90 degrees.

## Other examples

- `demo.py`: portrait touch button and cooperative timer.
- `smoke.py`: portrait color bars, LVGL timer/event/flush checks.
- `touch_probe.py`: GT911 records without initializing LVGL or the display.
- `keyboard_demo.py`: full QWERTY keyboard linked to a single-line, 32-character
  user-ID field in landscape. Reuses the installed `clinical_demo.LandscapeDisplay`
  adapter; it does not change `main.py` or the clinical demo's autostart.

Run the keyboard example from this repository's root (select the P4's adapter,
not another board's `/dev/ttyACM0`):

```sh
mpremote connect /dev/serial/by-id/usb-1a86_USB_Single_Serial_5B91007562-if00 fs cp examples/keyboard_demo.py :keyboard_demo.py
mpremote connect /dev/serial/by-id/usb-1a86_USB_Single_Serial_5B91007562-if00 exec "import keyboard_demo; keyboard_demo.main()"
```

Native QWERTY key events were exercised on the ESP32-P4 and produced `qwerty`
in the linked text area. Physical key taps have not been independently checked.

All example application code is MIT licensed. The installed panel package's
ST7701 and EK79007 initialization tables retain their separate Apache-2.0
licenses; see the root README and package notices.
