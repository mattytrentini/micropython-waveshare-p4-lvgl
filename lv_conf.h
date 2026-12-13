// SPDX-License-Identifier: MIT
#ifndef P4_LVGL_CONF_H
#define P4_LVGL_CONF_H

#include "lv_binding_micropython/lv_conf.h"

// ThorVG is statically linked into this firmware. pycparser cannot consume the
// GCC visibility/deprecation attributes in its C API; only the parser pass
// strips attributes, while the real compiler keeps normal ABI annotations.
#define TVG_STATIC 1
#ifdef PYCPARSER
#define __attribute__(...)
#endif

// Keep the pinned binding unchanged; enable the native Lottie renderer here.
#undef LV_USE_LOTTIE
#define LV_USE_LOTTIE 1
#undef LV_USE_THORVG_INTERNAL
#define LV_USE_THORVG_INTERNAL 1
#undef LV_USE_VECTOR_GRAPHIC
#define LV_USE_VECTOR_GRAPHIC 1
#undef LV_USE_FLOAT
#define LV_USE_FLOAT 1
#undef LV_USE_MATRIX
#define LV_USE_MATRIX 1
#undef LV_DRAW_SW_SUPPORT_ARGB8888_PREMULTIPLIED
#define LV_DRAW_SW_SUPPORT_ARGB8888_PREMULTIPLIED 1

// ThorVG runs synchronously on the VM thread, with no C++ worker threads.
#undef LV_DRAW_SW_DRAW_UNIT_CNT
#define LV_DRAW_SW_DRAW_UNIT_CNT 1

#endif
