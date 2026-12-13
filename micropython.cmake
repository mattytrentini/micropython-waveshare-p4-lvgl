# SPDX-License-Identifier: MIT
if(NOT IDF_TARGET STREQUAL "esp32p4")
    message(FATAL_ERROR "p4_lvgl requires the ESP32-P4 target")
endif()

set(LV_CONF_PATH "${CMAKE_CURRENT_LIST_DIR}/lv_conf.h")
include(${CMAKE_CURRENT_LIST_DIR}/lv_binding_micropython/micropython.cmake)
# The pinned binding collects C files only; ThorVG's renderer is C++.
file(GLOB THORVG_SOURCES CONFIGURE_DEPENDS
    "${CMAKE_CURRENT_LIST_DIR}/lv_binding_micropython/lvgl/src/libs/thorvg/*.cpp"
)
# A real library avoids the binding's duplicate main/ELF source compilation
# and keeps every ThorVG allocation on the same native heap.
add_library(p4_thorvg STATIC ${THORVG_SOURCES})
# Match IDF's optimization, ABI/ISA overrides and C++ runtime settings.
idf_build_get_property(P4_THORVG_COMPILE_OPTIONS COMPILE_OPTIONS)
idf_build_get_property(P4_THORVG_CXX_OPTIONS CXX_COMPILE_OPTIONS)
target_compile_options(p4_thorvg PRIVATE
    ${P4_THORVG_COMPILE_OPTIONS} ${P4_THORVG_CXX_OPTIONS}
)
target_include_directories(p4_thorvg PRIVATE
    "${CMAKE_CURRENT_LIST_DIR}/lv_binding_micropython"
)
target_compile_definitions(p4_thorvg PRIVATE
    LV_CONF_PATH="${LV_CONF_PATH}"
    LV_KCONFIG_IGNORE
    lv_malloc=p4_thorvg_malloc
    lv_zalloc=p4_thorvg_zalloc
    lv_realloc=p4_thorvg_realloc
    lv_strdup=p4_thorvg_strdup
    lv_free=p4_thorvg_free
)
target_link_libraries(p4_thorvg PRIVATE idf::freertos)
target_link_libraries(lvgl_interface INTERFACE p4_thorvg)
# The pinned binding truncates lv_mp.c to a configure-time placeholder.
# Invalidate its preprocessing input so Ninja regenerates both stages, while
# keeping the placeholder available for IDF's cross-directory source lookup.
file(REMOVE "${LV_MP}.pp")
include(${CMAKE_CURRENT_LIST_DIR}/native/micropython.cmake)

# Install the VM startup hook in core sources too, without patching the port.
target_compile_options(usermod INTERFACE
    "-include" "${CMAKE_CURRENT_LIST_DIR}/native/runtime.h"
)
# ThorVG's RLE rasterizer alone uses 16 KiB of stack; the default VM task is
# also 16 KiB. Leave room for its caller, Python frames and binding callbacks.
target_compile_definitions(usermod INTERFACE MICROPY_TASK_STACK_SIZE=32768)
# Tear down LVGL/ThorVG before gc_sweep_all, never from a GC finalizer.
target_link_options(usermod INTERFACE "-Wl,--wrap=gc_sweep_all")
