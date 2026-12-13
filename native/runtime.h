// SPDX-License-Identifier: MIT
#ifndef P4_LVGL_RUNTIME_H
#define P4_LVGL_RUNTIME_H

#ifdef MICROPY_PORT_INIT_FUNC
#error "p4_lvgl needs to be composed with the existing VM initialization hook"
#endif

#ifdef __cplusplus
extern "C" {
#endif
void p4_lvgl_runtime_init(void);
#ifdef __cplusplus
}
#endif

// Clear retained VM fields before import. The gc_sweep_all linker wrapper
// performs native LVGL/ThorVG teardown before the old GC heap is reclaimed.
#define MICROPY_PORT_INIT_FUNC p4_lvgl_runtime_init()

#endif
