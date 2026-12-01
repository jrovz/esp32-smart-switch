/*
 * PLC_ESP32 V2: firmware propio (ESP-IDF v6.1) del interruptor inteligente de 1 canal.
 *
 * Reglas de diseño (de la auditoría de la rev. 4):
 *  - El relé se fija en bajo antes que cualquier otra cosa.
 *  - Todo funciona sin red: S1 y el botón de la tapa actúan en local.
 *  - El firmware nunca se reinicia por falta de red; un reinicio suelta el relé.
 *  - Solo la tarea de control cambia el relé; el resto publica eventos.
 */
#include "app_events.h"
#include "esp_log.h"
#include "esp_task_wdt.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "inputs.h"
#include "relay.h"
#include "sdkconfig.h"
#include "state_store.h"
#include "ui.h"

/* Espera antes de guardar en flash: varios cambios seguidos se escriben una sola vez. */
#define PERSIST_DELAY_MS 3000
#define HEARTBEAT_MS     1000

static const char *TAG = "app";

QueueHandle_t g_app_events;

static bool initial_relay_state(void)
{
#if CONFIG_APP_RESTORE_ON
    return true;
#elif CONFIG_APP_RESTORE_OFF
    return false;
#else
    return state_store_load_relay(false);
#endif
}

static bool s_persist_pending;
static TickType_t s_persist_at;

static void apply(bool on)
{
    if (on == relay_get()) {
        return;
    }
    relay_set(on);
    ui_show_relay(on);
    ui_wake();
    s_persist_pending = true;
    s_persist_at = xTaskGetTickCount() + pdMS_TO_TICKS(PERSIST_DELAY_MS);
}

static void control_task(void *arg)
{
    ESP_ERROR_CHECK(esp_task_wdt_add(NULL));

    TickType_t next_beat = xTaskGetTickCount();

    while (true) {
        app_event_t ev;
        if (xQueueReceive(g_app_events, &ev, pdMS_TO_TICKS(100)) == pdTRUE) {
            switch (ev) {
            case APP_EV_TOGGLE_S1:
                ESP_LOGI(TAG, "S1");
                apply(!relay_get());
                break;
            case APP_EV_TOGGLE_BUTTON:
                ESP_LOGI(TAG, "botón de la tapa");
                apply(!relay_get());
                break;
            case APP_EV_WAKE_SCREEN:
                ui_wake();
                break;
            case APP_EV_SET_ON:
                apply(true);
                break;
            case APP_EV_SET_OFF:
                apply(false);
                break;
            }
        }

        TickType_t now = xTaskGetTickCount();
        if (s_persist_pending && (int32_t)(now - s_persist_at) >= 0) {
            state_store_save_relay(relay_get());
            s_persist_pending = false;
        }
        if ((int32_t)(now - next_beat) >= 0) {
            leds_heartbeat();
            next_beat = now + pdMS_TO_TICKS(HEARTBEAT_MS);
        }
        esp_task_wdt_reset();
    }
}

void app_main(void)
{
    relay_init_safe(); /* primero: el relé no debe pulsar al arrancar */
    leds_init();
    state_store_init();

    bool on = initial_relay_state();
    relay_set(on);
    ESP_LOGI(TAG, "arranque: relé %s", on ? "encendido" : "apagado");

    if (ui_init()) {
        ui_show_relay(on);
    }

    g_app_events = xQueueCreate(16, sizeof(app_event_t));
    assert(g_app_events);
    xTaskCreate(control_task, "control", 4096, NULL, 5, NULL);

    inputs_start();
}
