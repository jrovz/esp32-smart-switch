#include "relay.h"

#include "board.h"
#include "esp_log.h"
#include "esp_timer.h"

static const char *TAG = "relay";
static bool s_relay_on;
static bool s_heartbeat;

#define IDENTIFY_PERIOD_MS 250
static esp_timer_handle_t s_identify_timer;
static volatile uint32_t s_identify_ticks; /* > 0 mientras parpadea */
static bool s_identify_led;

void relay_init_safe(void)
{
    /* Nivel bajo antes de pasar a salida: el relé no debe pulsar al arrancar.
     * Durante el arranque de la ROM el pin queda flotante y lo sostiene R5 (100 k a GND). */
    gpio_set_level(BOARD_GPIO_RELAY, 0);
    const gpio_config_t cfg = {
        .pin_bit_mask = 1ULL << BOARD_GPIO_RELAY,
        .mode = GPIO_MODE_OUTPUT,
        .pull_up_en = GPIO_PULLUP_DISABLE,
        .pull_down_en = GPIO_PULLDOWN_ENABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    ESP_ERROR_CHECK(gpio_config(&cfg));
    gpio_set_level(BOARD_GPIO_RELAY, 0);
    s_relay_on = false;
}

void relay_set(bool on)
{
    gpio_set_level(BOARD_GPIO_RELAY, on ? 1 : 0);
    if (s_identify_ticks == 0) {
        gpio_set_level(BOARD_GPIO_TAPA_LED, on ? 1 : 0);
    }
    if (on != s_relay_on) {
        ESP_LOGI(TAG, "relé %s", on ? "ENCENDIDO" : "APAGADO");
    }
    s_relay_on = on;
}

bool relay_get(void)
{
    return s_relay_on;
}

void leds_init(void)
{
    gpio_set_level(BOARD_GPIO_LED_STATUS, 0);
    gpio_set_level(BOARD_GPIO_TAPA_LED, 0);
    const gpio_config_t cfg = {
        .pin_bit_mask = (1ULL << BOARD_GPIO_LED_STATUS) | (1ULL << BOARD_GPIO_TAPA_LED),
        .mode = GPIO_MODE_OUTPUT,
        .pull_up_en = GPIO_PULLUP_DISABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    ESP_ERROR_CHECK(gpio_config(&cfg));
}

void leds_heartbeat(void)
{
    s_heartbeat = !s_heartbeat;
    gpio_set_level(BOARD_GPIO_LED_STATUS, s_heartbeat ? 1 : 0);
}

static void identify_cb(void *arg)
{
    if (s_identify_ticks == 0) {
        return;
    }
    if (--s_identify_ticks == 0) {
        esp_timer_stop(s_identify_timer);
        gpio_set_level(BOARD_GPIO_TAPA_LED, s_relay_on ? 1 : 0);
        return;
    }
    s_identify_led = !s_identify_led;
    gpio_set_level(BOARD_GPIO_TAPA_LED, s_identify_led ? 1 : 0);
}

void leds_identify(uint16_t seconds)
{
    if (!s_identify_timer) {
        const esp_timer_create_args_t args = {.callback = identify_cb, .name = "identify"};
        if (esp_timer_create(&args, &s_identify_timer) != ESP_OK) {
            return;
        }
    }
    esp_timer_stop(s_identify_timer);
    s_identify_ticks = (uint32_t)seconds * (1000 / IDENTIFY_PERIOD_MS);
    if (s_identify_ticks > 0) {
        esp_timer_start_periodic(s_identify_timer, IDENTIFY_PERIOD_MS * 1000);
    } else {
        gpio_set_level(BOARD_GPIO_TAPA_LED, s_relay_on ? 1 : 0);
    }
}
