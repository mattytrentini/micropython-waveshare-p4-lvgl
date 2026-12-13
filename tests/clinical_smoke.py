# SPDX-License-Identifier: MIT
"""Real-board check; install clinical_ui.py and clinical_demo.py first.

Run from the external repository root:
    mpremote connect /dev/ttyACM0 run tests/clinical_smoke.py

Checks actual LVGL events and display flushes, not physical touch alignment.
"""

import lvgl as lv
from clinical_demo import ClinicalDemo

app = ClinicalDemo(brightness=0)
try:
    display = app.board.display
    view = app.view
    assert display.get_horizontal_resolution() == 800
    assert display.get_vertical_resolution() == 480
    disabled = lv.STATE.DISABLED
    assert not view.buttons[0].has_state(disabled)
    assert all(button.has_state(disabled) for button in view.buttons[1:])
    # Direct events bypass LVGL's pointer hit testing: the callback itself must
    # reject disabled actions rather than allowing out-of-order progression.
    view.buttons[3].send_event(lv.EVENT.CLICKED, None)
    assert not view.buttons[0].has_state(disabled)
    for step in range(1, 9):
        assert not view.buttons[step - 1].has_state(disabled)
        view.buttons[step - 1].send_event(lv.EVENT.CLICKED, None)
        app.board.service(20)
    assert all(button.has_state(disabled) for button in view.buttons)
    assert not view.stop_button.has_state(disabled)
    view.stop_button.send_event(lv.EVENT.CLICKED, None)
    assert all(button.has_state(disabled) for button in view.buttons)
    assert not view.stop_button.has_state(disabled)
    app.board.service(20)
    print("PASS: landscape, disabled-event guard, all eight steps, Stop after completion")
finally:
    app.deinit()

app = ClinicalDemo(rotation=270, brightness=0)
try:
    app.view.stop_button.send_event(lv.EVENT.CLICKED, None)
    assert all(button.has_state(lv.STATE.DISABLED) for button in app.view.buttons)
    app.view.buttons[0].send_event(lv.EVENT.CLICKED, None)
    assert all(button.has_state(lv.STATE.DISABLED) for button in app.view.buttons)
    for _ in range(10):
        app.board.service(20)
    print("PASS: opposite landscape orientation and Stop before progression")
finally:
    app.deinit()
