#include "inputs.h"

#include "app_events.h"
#include "board.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/task.h"
#include "input_logic.h"
#include "sdkconfig.h"

#define SAMPLE_PERIOD_US (5 * 1000)

static const char *TAG = "inputs";

static debounce_t s_s1;
static debounce_t s_btn_db;
static click_t s_btn;
static esp_timer_handle_t s_timer;

#if CONFIG_APP_S1_MODE_PUSH
static const s1_mode_t S1_MODE = S1_MODE_PUSH;
#else
static const s1_mode_t S1_MODE = S1_MODE_TOGGLE;
#endif

static uint32_t now_ms(void)
{
    return (uint32_t)(esp_timer_get_time() / 1000);
}

/* S1 es activo en bajo: el optoacoplador conduce y lleva SW_IN a GND. */
static bool read_s1(void)
{
    return gpio_get_level(BOARD_GPIO_S1) == 0;
}

static bool read_btn(void)
{
    int level = gpio_get_level(BOARD_GPIO_TAPA_BTN);
#if CONFIG_APP_TAPA_BTN_ACTIVE_HIGH
    return level == 1;
#else
    return level == 0;
#endif
}

static void post(app_ev_type_t type, proto_source_t src)
{
    /* Se llama desde la tarea de esp_timer: app_post nunca bloquea. */
    if (!app_post((app_event_t){.type = type, .source = src})) {
        ESP_LOGW(TAG, "cola llena, evento %d descartado", type);
    }
}

static void sample_cb(void *arg)
{
    uint32_t t = now_ms();

    if (debounce_update(&s_s1, read_s1(), t) && s1_should_toggle(S1_MODE, s_s1.stable)) {
        post(APP_EV_TOGGLE, PROTO_SRC_S1);
    }

    debounce_update(&s_btn_db, read_btn(), t);
    switch (click_update(&s_btn, s_btn_db.stable, t)) {
    case CLICK_SHORT:
        post(APP_EV_BUTTON_SHORT, PROTO_SRC_BUTTON);
        break;
    case CLICK_LONG:
        post(APP_EV_WAKE_SCREEN, PROTO_SRC_BUTTON);
        break;
    case CLICK_SETUP:
        post(APP_EV_SETUP_MODE, PROTO_SRC_BUTTON);
        break;
    default:
        break;
    }
}

void inputs_start(void)
{
    /* S1 ya tiene pull-up externo de 47 k: no se añade el interno. */
    const gpio_config_t s1_cfg = {
        .pin_bit_mask = 1ULL << BOARD_GPIO_S1,
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_DISABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    ESP_ERROR_CHECK(gpio_config(&s1_cfg));

    /* La placa no tiene resistencia en TAPA_BTN: sin la tapa conectada, la entrada
     * flotaría y podría alternar la luz sola. Se fija con el pull interno. */
    const gpio_config_t btn_cfg = {
        .pin_bit_mask = 1ULL << BOARD_GPIO_TAPA_BTN,
        .mode = GPIO_MODE_INPUT,
#if CONFIG_APP_TAPA_BTN_ACTIVE_HIGH
        .pull_up_en = GPIO_PULLUP_DISABLE,
        .pull_down_en = GPIO_PULLDOWN_ENABLE,
#else
        .pull_up_en = GPIO_PULLUP_ENABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
#endif
        .intr_type = GPIO_INTR_DISABLE,
    };
    ESP_ERROR_CHECK(gpio_config(&btn_cfg));

    /* Espera a que el RC de S1 (47 k x 1 uF ~ 47 ms) se asiente antes de tomar el estado inicial. */
    vTaskDelay(pdMS_TO_TICKS(150));

    uint32_t t = now_ms();
    debounce_init(&s_s1, read_s1(), CONFIG_APP_S1_DEBOUNCE_MS, t);
    debounce_init(&s_btn_db, read_btn(), CONFIG_APP_BTN_DEBOUNCE_MS, t);
    click_init(&s_btn, CONFIG_APP_BTN_LONG_MS, CONFIG_APP_BTN_SETUP_MS);
    /* Si el botón ya está activo al arrancar, se ignora hasta que se suelte. */
    s_btn.pressed = s_btn_db.stable;
    s_btn.long_fired = s_btn_db.stable;
    s_btn.setup_fired = s_btn_db.stable;

    ESP_LOGI(TAG, "S1 en modo %s, estado inicial %s",
             S1_MODE == S1_MODE_PUSH ? "pulsador" : "palanca", s_s1.stable ? "cerrado" : "abierto");

    const esp_timer_create_args_t args = {
        .callback = sample_cb,
        .name = "inputs",
    };
    ESP_ERROR_CHECK(esp_timer_create(&args, &s_timer));
    ESP_ERROR_CHECK(esp_timer_start_periodic(s_timer, SAMPLE_PERIOD_US));
}
