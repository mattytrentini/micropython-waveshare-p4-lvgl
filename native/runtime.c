// SPDX-License-Identifier: MIT
#include "lvgl/lvgl.h"

extern void mp_lv_deinit_gc(void);
extern void *mp_lv_roots;
extern void __real_gc_sweep_all(void);

// The ESP32 port calls gc_sweep_all at VM teardown. Linker wrapping provides
// the pre-sweep lifecycle hook without modifying MicroPython core. Teardown
// must run outside the collector: LVGL deletes widgets and frees GC-backed
// structures while ThorVG releases its separately owned native allocations.
void __wrap_gc_sweep_all(void) {
    if (mp_lv_roots != NULL && lv_is_initialized()) {
        lv_deinit();
    }
    __real_gc_sweep_all();
}

void p4_lvgl_runtime_init(void) {
    // ESP32 retains VM fields across reset. Never reuse roots from an old heap.
    mp_lv_deinit_gc();
}
