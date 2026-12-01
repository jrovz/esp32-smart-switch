#include "relay.h"

#include "board.h"
#include "esp_log.h"

static const char *TAG = "relay";
static bool s_relay_on;
static bool s_heartbeat;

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
    gpio_set_level(BOARD_GPIO_TAPA_LED, on ? 1 : 0);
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
