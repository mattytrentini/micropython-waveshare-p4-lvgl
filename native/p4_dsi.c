// SPDX-FileCopyrightText: 2026 p4_lvgl contributors
// SPDX-License-Identifier: MIT
// Original MicroPython glue using Espressif's Apache-2.0 ESP-IDF APIs.
// No LVGL binding or vendor Python driver implementation is incorporated.

#include <stdint.h>
#include <string.h>

#include "py/runtime.h"
#include "esp_clk_tree.h"
#include "esp_err.h"
#include "esp_ldo_regulator.h"
#include "esp_lcd_mipi_dsi.h"
#include "esp_lcd_panel_io.h"
#include "esp_lcd_panel_ops.h"
#include "esp_log.h"

#if !CONFIG_IDF_TARGET_ESP32P4
#error "_p4_dsi requires ESP32-P4"
#endif
#if MICROPY_PY_THREAD && !MICROPY_PY_THREAD_GIL
#error "_p4_dsi requires the MicroPython GIL when threading is enabled"
#endif

// ESP-IDF does not arbitrate esp_lcd_new_dsi_bus(bus_id=0) ownership. Do not
// root the object here: unreachable panels must still be collected/finalised.
// All entry points retain the GIL, including blocking IDF calls and CPU copies.
static bool p4_dsi_bus_in_use;

typedef struct {
    mp_obj_base_t base;
    esp_ldo_channel_handle_t ldo;
    esp_lcd_dsi_bus_handle_t bus;
    esp_lcd_panel_io_handle_t io;
    esp_lcd_panel_handle_t panel;
    int width;
    int height;
    bool owns_bus;
    bool started;
} p4_dsi_panel_obj_t;

static const mp_obj_type_t p4_dsi_panel_type;

static void p4_dsi_check(esp_err_t err, const char *operation) {
    if (err != ESP_OK) {
        mp_raise_msg_varg(&mp_type_OSError, MP_ERROR_TEXT("%s: %s (0x%x)"),
            operation, esp_err_to_name(err), (unsigned int)err);
    }
}

// Release dependants before dependencies. On a failed deletion leave the
// handle intact and do not free resources it may still reference.
// Use the public deletion contract, without peeking into private IDF structs.
// In IDF 5.5.2/5.5.5 DPI deletion disables the bridge but does not explicitly
// abort its DMA channel before deleting it. This profile has no other
// DW-GDMA clients; teardown with concurrent camera/other DW-GDMA clients is
// not established and must not be assumed safe by applications.
static esp_err_t p4_dsi_close(p4_dsi_panel_obj_t *self) {
    esp_err_t err;
    if (self->panel != NULL) {
        err = esp_lcd_panel_del(self->panel);
        if (err != ESP_OK) {
            return err;
        }
        self->panel = NULL;
    }
    self->started = false;
    if (self->io != NULL) {
        err = esp_lcd_panel_io_del(self->io);
        if (err != ESP_OK) {
            return err;
        }
        self->io = NULL;
    }
    if (self->bus != NULL) {
        err = esp_lcd_del_dsi_bus(self->bus);
        if (err != ESP_OK) {
            return err;
        }
        self->bus = NULL;
    }
    if (self->ldo != NULL) {
        err = esp_ldo_release_channel(self->ldo);
        if (err != ESP_OK) {
            return err;
        }
        self->ldo = NULL;
    }
    if (self->owns_bus) {
        p4_dsi_bus_in_use = false;
        self->owns_bus = false;
    }
    return ESP_OK;
}

static void p4_dsi_require_open(p4_dsi_panel_obj_t *self) {
    if (self->panel == NULL || self->io == NULL) {
        mp_raise_ValueError(MP_ERROR_TEXT("DSIPanel is deinitialised"));
    }
}

static mp_obj_t p4_dsi_panel_make_new(const mp_obj_type_t *type, size_t n_args,
    size_t n_kw, const mp_obj_t *all_args) {
    enum {
        ARG_width, ARG_height, ARG_hsync, ARG_hbp, ARG_hfp,
        ARG_vsync, ARG_vbp, ARG_vfp, ARG_lanes, ARG_lane_rate,
        ARG_pixel_clock, ARG_ldo_channel, ARG_ldo_mv,
    };
    static const mp_arg_t allowed_args[] = {
        { MP_QSTR_width, MP_ARG_KW_ONLY | MP_ARG_REQUIRED | MP_ARG_INT, {.u_int = 0} },
        { MP_QSTR_height, MP_ARG_KW_ONLY | MP_ARG_REQUIRED | MP_ARG_INT, {.u_int = 0} },
        { MP_QSTR_hsync, MP_ARG_KW_ONLY | MP_ARG_REQUIRED | MP_ARG_INT, {.u_int = 0} },
        { MP_QSTR_hbp, MP_ARG_KW_ONLY | MP_ARG_REQUIRED | MP_ARG_INT, {.u_int = 0} },
        { MP_QSTR_hfp, MP_ARG_KW_ONLY | MP_ARG_REQUIRED | MP_ARG_INT, {.u_int = 0} },
        { MP_QSTR_vsync, MP_ARG_KW_ONLY | MP_ARG_REQUIRED | MP_ARG_INT, {.u_int = 0} },
        { MP_QSTR_vbp, MP_ARG_KW_ONLY | MP_ARG_REQUIRED | MP_ARG_INT, {.u_int = 0} },
        { MP_QSTR_vfp, MP_ARG_KW_ONLY | MP_ARG_REQUIRED | MP_ARG_INT, {.u_int = 0} },
        { MP_QSTR_lanes, MP_ARG_KW_ONLY | MP_ARG_INT, {.u_int = 2} },
        { MP_QSTR_lane_rate, MP_ARG_KW_ONLY | MP_ARG_INT, {.u_int = 500} },
        { MP_QSTR_pixel_clock, MP_ARG_KW_ONLY | MP_ARG_INT, {.u_int = 30000000} },
        { MP_QSTR_ldo_channel, MP_ARG_KW_ONLY | MP_ARG_INT, {.u_int = 3} },
        { MP_QSTR_ldo_mv, MP_ARG_KW_ONLY | MP_ARG_INT, {.u_int = 2500} },
    };
    mp_arg_val_t args[MP_ARRAY_SIZE(allowed_args)];
    mp_arg_parse_all_kw_array(n_args, n_kw, all_args,
        MP_ARRAY_SIZE(allowed_args), allowed_args, args);

    // The bridge's horizontal/vertical fields and totals are 12-bit; the
    // host's vertical sync/porches are 10-bit. Check before any IDF allocation.
    for (size_t i = ARG_width; i <= ARG_vfp; ++i) {
        if (args[i].u_int < 0 || args[i].u_int > 4095) {
            mp_raise_ValueError(MP_ERROR_TEXT("display timings must be 0..4095"));
        }
    }
    int width = args[ARG_width].u_int;
    int height = args[ARG_height].u_int;
    int hsync = args[ARG_hsync].u_int;
    int hbp = args[ARG_hbp].u_int;
    int hfp = args[ARG_hfp].u_int;
    int vsync = args[ARG_vsync].u_int;
    int vbp = args[ARG_vbp].u_int;
    int vfp = args[ARG_vfp].u_int;
    int htotal = width + hsync + hbp + hfp;
    int vtotal = height + vsync + vbp + vfp;
    if (width == 0 || height == 0 || hsync == 0 || vsync == 0
        || hfp == 0 || vfp == 0 || htotal > 4095 || vtotal > 4095
        || vsync > 1023 || vbp > 1023 || vfp > 1023) {
        mp_raise_ValueError(MP_ERROR_TEXT("invalid display timing totals or sync/porches"));
    }
    // The IDF scanout DMA transfers whole 64-bit words (four RGB565 pixels).
    if (((width * height) & 3) != 0) {
        mp_raise_ValueError(MP_ERROR_TEXT("frame pixel count must be a multiple of 4"));
    }
    if (args[ARG_lanes].u_int < 1 || args[ARG_lanes].u_int > 2) {
        mp_raise_ValueError(MP_ERROR_TEXT("lanes must be 1 or 2"));
    }
    // IDF 5.5.x sets the escape divider to lane_rate / 8 / 18, and its LL
    // asserts that this divider is greater than one. Avoid that fatal assert.
    if (args[ARG_lane_rate].u_int < 288 || args[ARG_lane_rate].u_int > 1500) {
        mp_raise_ValueError(MP_ERROR_TEXT("lane_rate must be 288..1500 Mbps"));
    }
    mp_int_t pixel_clock = args[ARG_pixel_clock].u_int;
    if (pixel_clock <= 0 || pixel_clock % 1000000 != 0) {
        mp_raise_ValueError(MP_ERROR_TEXT("pixel_clock must be a positive whole MHz in Hz"));
    }
    uint32_t source_hz;
    p4_dsi_check(esp_clk_tree_src_get_freq_hz(MIPI_DSI_DPI_CLK_SRC_DEFAULT,
        ESP_CLK_TREE_SRC_FREQ_PRECISION_CACHED, &source_hz), "DPI source clock");
    // Match IDF 5.5.x mipi_dsi_hal_host_dpi_calculate_divider: floor the
    // integer-MHz source/request ratio, then use source/divider for timing.
    // In particular EK79007 requests 52 MHz but 240/4 produces 60 MHz.
    // Retain the vendor request for IDF, and report any rounding explicitly.
    uint32_t requested_dpi_mhz = pixel_clock / 1000000;
    uint32_t source_mhz = source_hz / 1000000;
    uint32_t dpi_div = source_mhz / requested_dpi_mhz;
    if (dpi_div == 0 || dpi_div > 256) {
        mp_raise_ValueError(MP_ERROR_TEXT("pixel_clock needs a DPI divider 1..256"));
    }
    uint32_t dpi_mhz = source_mhz / dpi_div;
    if (source_hz / dpi_div != (uint32_t)pixel_clock) {
        ESP_LOGW("p4_dsi", "DPI requested %lu Hz, actual %lu Hz (divider %lu)",
            (unsigned long)pixel_clock, (unsigned long)(source_hz / dpi_div),
            (unsigned long)dpi_div);
    }
    uint32_t lane_rate = args[ARG_lane_rate].u_int;
    // HAL converts horizontal pixels to lane-byte-clock cycles before writing
    // 12-bit sync/back-porch and 15-bit line-length host registers.
    if ((uint64_t)hsync * lane_rate < 8 * dpi_mhz
        || (uint64_t)hsync * lane_rate / (8 * dpi_mhz) > 4095
        || (uint64_t)hbp * lane_rate / (8 * dpi_mhz) > 4095
        || (uint64_t)htotal * lane_rate / (8 * dpi_mhz) > 32767) {
        mp_raise_ValueError(MP_ERROR_TEXT("horizontal timing exceeds DSI lane clock limits"));
    }
    if (args[ARG_ldo_channel].u_int <= 0 || args[ARG_ldo_channel].u_int > 4
        || args[ARG_ldo_mv].u_int < 500 || args[ARG_ldo_mv].u_int > 2700) {
        mp_raise_ValueError(MP_ERROR_TEXT("ldo_channel must be 1..4 and ldo_mv 500..2700"));
    }
    if (p4_dsi_bus_in_use) {
        mp_raise_msg(&mp_type_OSError, MP_ERROR_TEXT("DSI bus is already in use"));
    }

    p4_dsi_panel_obj_t *self = mp_obj_malloc_with_finaliser(p4_dsi_panel_obj_t, type);
    self->ldo = NULL;
    self->bus = NULL;
    self->io = NULL;
    self->panel = NULL;
    self->width = width;
    self->height = height;
    self->started = false;
    self->owns_bus = true;
    p4_dsi_bus_in_use = true;

    esp_ldo_channel_config_t ldo_config = {
        .chan_id = args[ARG_ldo_channel].u_int,
        .voltage_mv = args[ARG_ldo_mv].u_int,
    };
    esp_lcd_dsi_bus_config_t bus_config = {
        .bus_id = 0,
        .num_data_lanes = args[ARG_lanes].u_int,
        .phy_clk_src = 0, // IDF selects the source appropriate to chip revision.
        .lane_bit_rate_mbps = lane_rate,
    };
    esp_lcd_dbi_io_config_t io_config = {
        .virtual_channel = 0,
        .lcd_cmd_bits = 8,
        .lcd_param_bits = 8,
    };
    esp_lcd_dpi_panel_config_t panel_config = {
        .virtual_channel = 0,
        .dpi_clk_src = MIPI_DSI_DPI_CLK_SRC_DEFAULT,
        .dpi_clock_freq_mhz = requested_dpi_mhz,
        .pixel_format = LCD_COLOR_PIXEL_FORMAT_RGB565,
        .in_color_format = LCD_COLOR_FMT_RGB565,
        .out_color_format = LCD_COLOR_FMT_RGB565,
        .num_fbs = 1,
        .video_timing = {
            .h_size = width,
            .v_size = height,
            .hsync_pulse_width = hsync,
            .hsync_back_porch = hbp,
            .hsync_front_porch = hfp,
            .vsync_pulse_width = vsync,
            .vsync_back_porch = vbp,
            .vsync_front_porch = vfp,
        },
        .flags = {.use_dma2d = false},
    };
    const char *operation = "LDO acquire";
    esp_err_t err = esp_ldo_acquire_channel(&ldo_config, &self->ldo);
    if (err == ESP_OK) {
        operation = "DSI bus create";
        err = esp_lcd_new_dsi_bus(&bus_config, &self->bus);
    }
    if (err == ESP_OK) {
        operation = "DBI IO create";
        err = esp_lcd_new_panel_io_dbi(self->bus, &io_config, &self->io);
    }
    if (err == ESP_OK) {
        operation = "DPI panel create";
        // IDF 5.5.x allocates this single framebuffer using
        // MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT | MALLOC_CAP_DMA, initially black.
        err = esp_lcd_new_panel_dpi(self->bus, &panel_config, &self->panel);
    }
    if (err != ESP_OK) {
        esp_err_t cleanup_err = p4_dsi_close(self);
        if (cleanup_err != ESP_OK) {
            ESP_LOGE("p4_dsi", "constructor cleanup: %s", esp_err_to_name(cleanup_err));
        }
        p4_dsi_check(err, operation);
    }
    return MP_OBJ_FROM_PTR(self);
}

static mp_obj_t p4_dsi_panel_tx_param(size_t n_args, const mp_obj_t *args) {
    p4_dsi_panel_obj_t *self = MP_OBJ_TO_PTR(args[0]);
    p4_dsi_require_open(self);
    mp_int_t command = mp_obj_get_int(args[1]);
    if (command < 0 || command > 255) {
        mp_raise_ValueError(MP_ERROR_TEXT("command must be 0..255"));
    }
    mp_buffer_info_t buffer = {.buf = NULL, .len = 0};
    if (n_args == 3) {
        mp_get_buffer_raise(args[2], &buffer, MP_BUFFER_READ);
    }
    // This board-register transport covers the ST7701 and EK79007 register
    // tables (at most 16 parameters), not arbitrary DCS pixel streaming.
    // This is an API scope limit, not a claim about undocumented FIFO depth.
    if (buffer.len > 16) {
        mp_raise_ValueError(MP_ERROR_TEXT("register payload must be at most 16 bytes"));
    }
    // IDF's DCS HAL merges the first three parameter bytes with the command,
    // then does uint32_t loads, including its final partial word. Offset the
    // scratch input by one byte, aligning those loads, and pad the final word.
    // Short writes need no copying; longer writes use no heap allocation.
    uint32_t scratch[5];
    const void *data = buffer.buf;
    if (buffer.len > 3) {
        uint8_t *padded = (uint8_t *)scratch + 1;
        memcpy(padded, buffer.buf, buffer.len);
        memset(padded + buffer.len, 0, 3);
        data = padded;
    }
    // The vendor HAL busy-waits its FIFOs. Disconnected hardware does not
    // have a bounded-latency guarantee; no Python ISR callback is involved.
    p4_dsi_check(esp_lcd_panel_io_tx_param(self->io, command, data, buffer.len),
        "DCS write");
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(p4_dsi_panel_tx_param_obj, 2, 3, p4_dsi_panel_tx_param);

static mp_obj_t p4_dsi_panel_start(mp_obj_t self_in) {
    p4_dsi_panel_obj_t *self = MP_OBJ_TO_PTR(self_in);
    p4_dsi_require_open(self);
    if (!self->started) {
        // DPI init starts scanout, but sends no controller register table and
        // toggles no reset/backlight GPIO. Python must initialise those first.
        p4_dsi_check(esp_lcd_panel_init(self->panel), "DPI panel init");
        self->started = true;
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_1(p4_dsi_panel_start_obj, p4_dsi_panel_start);

static mp_obj_t p4_dsi_panel_draw_bitmap(size_t n_args, const mp_obj_t *args) {
    (void)n_args;
    p4_dsi_panel_obj_t *self = MP_OBJ_TO_PTR(args[0]);
    p4_dsi_require_open(self);
    if (!self->started) {
        mp_raise_ValueError(MP_ERROR_TEXT("DSIPanel is not started"));
    }
    mp_int_t x0 = mp_obj_get_int(args[1]);
    mp_int_t y0 = mp_obj_get_int(args[2]);
    mp_int_t x1 = mp_obj_get_int(args[3]);
    mp_int_t y1 = mp_obj_get_int(args[4]);
    if (x0 < 0 || y0 < 0 || x1 <= x0 || y1 <= y0
        || x1 > self->width || y1 > self->height) {
        mp_raise_ValueError(MP_ERROR_TEXT("invalid bitmap rectangle (end coordinates are exclusive)"));
    }
    mp_buffer_info_t buffer;
    mp_get_buffer_raise(args[5], &buffer, MP_BUFFER_READ);
    size_t required = (size_t)(x1 - x0) * (size_t)(y1 - y0) * 2;
    if (buffer.len < required) {
        mp_raise_ValueError(MP_ERROR_TEXT("buffer is too short for RGB565 rectangle"));
    }
    // No DMA2D: IDF memcpy's each compact RGB565 row and writes back the
    // PSRAM cache before returning. No source pointer is retained. Single
    // framebuffer scanout can tear; completion is NOT a VSYNC/tear-free fence.
    p4_dsi_check(esp_lcd_panel_draw_bitmap(self->panel, x0, y0, x1, y1, buffer.buf),
        "DPI bitmap copy");
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(p4_dsi_panel_draw_bitmap_obj, 6, 6, p4_dsi_panel_draw_bitmap);

static mp_obj_t p4_dsi_panel_deinit(mp_obj_t self_in) {
    p4_dsi_check(p4_dsi_close(MP_OBJ_TO_PTR(self_in)), "DSIPanel deinit");
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_1(p4_dsi_panel_deinit_obj, p4_dsi_panel_deinit);

static mp_obj_t p4_dsi_panel_finalise(mp_obj_t self_in) {
    // GC and ESP32 soft-reset gc_sweep_all call this while holding the GIL.
    // No user callbacks (ISR or otherwise) ever reference this Python object.
    esp_err_t err = p4_dsi_close(MP_OBJ_TO_PTR(self_in));
    if (err != ESP_OK) {
        ESP_LOGE("p4_dsi", "finaliser cleanup: %s", esp_err_to_name(err));
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_1(p4_dsi_panel_finalise_obj, p4_dsi_panel_finalise);

static const mp_rom_map_elem_t p4_dsi_panel_locals_table[] = {
    { MP_ROM_QSTR(MP_QSTR_tx_param), MP_ROM_PTR(&p4_dsi_panel_tx_param_obj) },
    { MP_ROM_QSTR(MP_QSTR_start), MP_ROM_PTR(&p4_dsi_panel_start_obj) },
    { MP_ROM_QSTR(MP_QSTR_draw_bitmap), MP_ROM_PTR(&p4_dsi_panel_draw_bitmap_obj) },
    { MP_ROM_QSTR(MP_QSTR_deinit), MP_ROM_PTR(&p4_dsi_panel_deinit_obj) },
    { MP_ROM_QSTR(MP_QSTR___del__), MP_ROM_PTR(&p4_dsi_panel_finalise_obj) },
};
static MP_DEFINE_CONST_DICT(p4_dsi_panel_locals, p4_dsi_panel_locals_table);

static MP_DEFINE_CONST_OBJ_TYPE(
    p4_dsi_panel_type,
    MP_QSTR_DSIPanel,
    MP_TYPE_FLAG_NONE,
    make_new, p4_dsi_panel_make_new,
    locals_dict, &p4_dsi_panel_locals
    );

static const mp_rom_map_elem_t p4_dsi_globals_table[] = {
    { MP_ROM_QSTR(MP_QSTR___name__), MP_ROM_QSTR(MP_QSTR__p4_dsi) },
    { MP_ROM_QSTR(MP_QSTR_DSIPanel), MP_ROM_PTR(&p4_dsi_panel_type) },
};
static MP_DEFINE_CONST_DICT(p4_dsi_globals, p4_dsi_globals_table);

const mp_obj_module_t p4_dsi_module = {
    .base = { &mp_type_module },
    .globals = (mp_obj_dict_t *)&p4_dsi_globals,
};
MP_REGISTER_MODULE(MP_QSTR__p4_dsi, p4_dsi_module);
