/*
 * Pantalla OLED SSD1306 de la tapa con LVGL 9.
 * Basado en el ejemplo oficial examples/peripherals/lcd/i2c_oled de ESP-IDF.
 */
#include "ui.h"

#include "sdkconfig.h"

#if !CONFIG_APP_OLED_ENABLE

bool ui_init(void) { return false; }
void ui_show_relay(bool on) { (void)on; }
void ui_wake(void) {}
void ui_set_status(const char *text) { (void)text; }
void ui_set_hint(const char *text) { (void)text; }

#else

#include <string.h>
#include <sys/lock.h>
#include <sys/param.h>
#include <unistd.h>

#include "board.h"
#include "driver/i2c_master.h"
#include "esp_heap_caps.h"
#include "esp_lcd_panel_io.h"
#include "esp_lcd_panel_ops.h"
#include "esp_lcd_panel_vendor.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "lvgl.h"

#define LVGL_TICK_MS      5
#define LVGL_PALETTE_SIZE 8 /* LVGL reserva 8 bytes de paleta al inicio del búfer I1 */
#define LVGL_TASK_STACK   (4 * 1024)
#define LVGL_TASK_PRIO    2

static const char *TAG = "ui";

static bool s_ready;
static esp_lcd_panel_handle_t s_panel;
static _lock_t s_lock;
static lv_obj_t *s_state_label;
static lv_obj_t *s_top_label;
static lv_obj_t *s_hint_label;
static int64_t s_screen_off_at_us;
static bool s_screen_on;
static uint8_t s_oled_buf[BOARD_OLED_WIDTH * BOARD_OLED_HEIGHT / 8];

static bool flush_ready_cb(esp_lcd_panel_io_handle_t io, esp_lcd_panel_io_event_data_t *edata, void *ctx)
{
    lv_display_flush_ready((lv_display_t *)ctx);
    return false;
}

/* Convierte el búfer I1 de LVGL (filas, MSB primero) a páginas verticales del SSD1306. */
static void flush_cb(lv_display_t *disp, const lv_area_t *area, uint8_t *px_map)
{
    px_map += LVGL_PALETTE_SIZE;
    uint16_t hor_res = lv_display_get_physical_horizontal_resolution(disp);
    for (int y = area->y1; y <= area->y2; y++) {
        for (int x = area->x1; x <= area->x2; x++) {
            bool lit = px_map[(hor_res >> 3) * y + (x >> 3)] & (1 << (7 - x % 8));
            uint8_t *b = s_oled_buf + hor_res * (y >> 3) + x;
            if (lit) {
                *b &= ~(1 << (y % 8));
            } else {
                *b |= (1 << (y % 8));
            }
        }
    }
    esp_lcd_panel_draw_bitmap(s_panel, area->x1, area->y1, area->x2 + 1, area->y2 + 1, s_oled_buf);
}

static void tick_cb(void *arg)
{
    lv_tick_inc(LVGL_TICK_MS);
}

static void set_screen(bool on)
{
    if (on != s_screen_on) {
        esp_lcd_panel_disp_on_off(s_panel, on);
        s_screen_on = on;
    }
}

static void lvgl_task(void *arg)
{
    while (true) {
        _lock_acquire(&s_lock);
        uint32_t wait_ms = lv_timer_handler();
        if (s_screen_on && esp_timer_get_time() >= s_screen_off_at_us) {
            set_screen(false); /* alarga la vida del panel OLED */
        }
        _lock_release(&s_lock);
        wait_ms = MAX(wait_ms, 1000 / CONFIG_FREERTOS_HZ);
        wait_ms = MIN(wait_ms, 500);
        usleep(1000 * wait_ms);
    }
}

static void build_screen(lv_display_t *disp)
{
    lv_obj_t *scr = lv_display_get_screen_active(disp);

    s_top_label = lv_label_create(scr);
    lv_obj_set_style_text_font(s_top_label, &lv_font_montserrat_12, 0);
    lv_obj_set_width(s_top_label, BOARD_OLED_WIDTH);
    lv_label_set_long_mode(s_top_label, LV_LABEL_LONG_MODE_DOTS);
    lv_obj_set_style_text_align(s_top_label, LV_TEXT_ALIGN_CENTER, 0);
    lv_label_set_text(s_top_label, "Interruptor V2");
    lv_obj_align(s_top_label, LV_ALIGN_TOP_MID, 0, 0);

    s_state_label = lv_label_create(scr);
    lv_obj_set_style_text_font(s_state_label, &lv_font_montserrat_20, 0);
    lv_label_set_text(s_state_label, "APAGADA");
    lv_obj_align(s_state_label, LV_ALIGN_CENTER, 0, 2);

    s_hint_label = lv_label_create(scr);
    lv_obj_set_style_text_font(s_hint_label, &lv_font_montserrat_12, 0);
    lv_obj_set_width(s_hint_label, BOARD_OLED_WIDTH);
    lv_label_set_long_mode(s_hint_label, LV_LABEL_LONG_MODE_SCROLL_CIRCULAR);
    lv_obj_set_style_text_align(s_hint_label, LV_TEXT_ALIGN_CENTER, 0);
    lv_label_set_text(s_hint_label, "toca para cambiar");
    lv_obj_align(s_hint_label, LV_ALIGN_BOTTOM_MID, 0, 0);
}

bool ui_init(void)
{
    i2c_master_bus_handle_t bus = NULL;
    const i2c_master_bus_config_t bus_cfg = {
        .clk_source = I2C_CLK_SRC_DEFAULT,
        .glitch_ignore_cnt = 7,
        .i2c_port = 0,
        .sda_io_num = BOARD_GPIO_I2C_SDA,
        .scl_io_num = BOARD_GPIO_I2C_SCL,
        .flags.enable_internal_pullup = false, /* la placa lleva 4k7 (R13, R14) */
    };
    ESP_ERROR_CHECK(i2c_new_master_bus(&bus_cfg, &bus));

    if (i2c_master_probe(bus, BOARD_OLED_I2C_ADDR, 50) != ESP_OK) {
        ESP_LOGW(TAG, "no hay OLED en 0x%02X: se sigue sin pantalla", BOARD_OLED_I2C_ADDR);
        return false;
    }

    esp_lcd_panel_io_handle_t io = NULL;
    const esp_lcd_panel_io_i2c_config_t io_cfg = {
        .dev_addr = BOARD_OLED_I2C_ADDR,
        .scl_speed_hz = BOARD_I2C_FREQ_HZ,
        .transaction_timeout_ms = 100,
        .control_phase_bytes = 1,
        .lcd_cmd_bits = 8,
        .lcd_param_bits = 8,
        .dc_bit_offset = 6,
    };
    ESP_ERROR_CHECK(esp_lcd_new_panel_io_i2c(bus, &io_cfg, &io));

    esp_lcd_panel_ssd1306_config_t ssd_cfg = {
        .height = BOARD_OLED_HEIGHT,
    };
    const esp_lcd_panel_dev_config_t panel_cfg = {
        .bits_per_pixel = 1,
        .reset_gpio_num = -1,
        .vendor_config = &ssd_cfg,
    };
    ESP_ERROR_CHECK(esp_lcd_new_panel_ssd1306(io, &panel_cfg, &s_panel));
    ESP_ERROR_CHECK(esp_lcd_panel_reset(s_panel));
    ESP_ERROR_CHECK(esp_lcd_panel_init(s_panel));
    ESP_ERROR_CHECK(esp_lcd_panel_disp_on_off(s_panel, true));
    s_screen_on = true;

    lv_init();
    lv_display_t *disp = lv_display_create(BOARD_OLED_WIDTH, BOARD_OLED_HEIGHT);
    lv_display_set_user_data(disp, s_panel);
    size_t buf_sz = BOARD_OLED_WIDTH * BOARD_OLED_HEIGHT / 8 + LVGL_PALETTE_SIZE;
    void *buf = heap_caps_calloc(1, buf_sz, MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    assert(buf);
    lv_display_set_color_format(disp, LV_COLOR_FORMAT_I1);
    lv_display_set_buffers(disp, buf, NULL, buf_sz, LV_DISPLAY_RENDER_MODE_FULL);
    lv_display_set_flush_cb(disp, flush_cb);

    const esp_lcd_panel_io_callbacks_t cbs = {
        .on_color_trans_done = flush_ready_cb,
    };
    esp_lcd_panel_io_register_event_callbacks(io, &cbs, disp);

    const esp_timer_create_args_t tick_args = {
        .callback = tick_cb,
        .name = "lvgl_tick",
    };
    esp_timer_handle_t tick = NULL;
    ESP_ERROR_CHECK(esp_timer_create(&tick_args, &tick));
    ESP_ERROR_CHECK(esp_timer_start_periodic(tick, LVGL_TICK_MS * 1000));

    _lock_acquire(&s_lock);
    build_screen(disp);
    s_screen_off_at_us = esp_timer_get_time() + (int64_t)CONFIG_APP_SCREEN_TIMEOUT_S * 1000000;
    _lock_release(&s_lock);

    xTaskCreate(lvgl_task, "lvgl", LVGL_TASK_STACK, NULL, LVGL_TASK_PRIO, NULL);
    s_ready = true;
    ESP_LOGI(TAG, "OLED lista");
    return true;
}

void ui_show_relay(bool on)
{
    if (!s_ready) {
        return;
    }
    _lock_acquire(&s_lock);
    lv_label_set_text(s_state_label, on ? "ENCENDIDA" : "APAGADA");
    _lock_release(&s_lock);
}

void ui_wake(void)
{
    if (!s_ready) {
        return;
    }
    _lock_acquire(&s_lock);
    s_screen_off_at_us = esp_timer_get_time() + (int64_t)CONFIG_APP_SCREEN_TIMEOUT_S * 1000000;
    set_screen(true);
    _lock_release(&s_lock);
}

static void set_if_changed(lv_obj_t *label, const char *text)
{
    if (!s_ready || !label || !text) {
        return;
    }
    _lock_acquire(&s_lock);
    if (strcmp(lv_label_get_text(label), text) != 0) {
        lv_label_set_text(label, text);
    }
    _lock_release(&s_lock);
}

void ui_set_status(const char *text)
{
    set_if_changed(s_top_label, text);
}

void ui_set_hint(const char *text)
{
    set_if_changed(s_hint_label, text);
}

#endif /* CONFIG_APP_OLED_ENABLE */
