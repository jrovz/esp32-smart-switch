/*
 * PLC_ESP32 V2: firmware propio (ESP-IDF v6.1) del interruptor inteligente de 1 canal.
 *
 * Reglas de diseño (auditoría de la rev. 4 y arquitectura del sistema):
 *  - El relé se fija en bajo antes que cualquier otra cosa.
 *  - Todo funciona sin red y sin central: S1 y el botón de la tapa actúan en local.
 *  - El firmware nunca se reinicia por falta de red; un reinicio suelta el relé.
 *  - Solo la tarea de control cambia el relé; el resto publica eventos en su cola.
 *  - La tarea de control nunca espera a la red: avisa a mqtt_link sin bloquear.
 */
#include <stdio.h>

#include "app_events.h"
#include "esp_log.h"
#include "esp_system.h"
#include "esp_task_wdt.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "inputs.h"
#include "lvgl.h"
#include "mqtt_link.h"
#include "relay.h"
#include "sdkconfig.h"
#include "settings.h"
#include "state_store.h"
#include "ui.h"
#include "wifi_mgr.h"

/* Espera antes de guardar en flash: varios cambios seguidos se escriben una sola vez. */
#define PERSIST_DELAY_MS 3000
#define HEARTBEAT_MS     1000
#define REBOOT_DELAY_MS  500 /* deja salir el ack de la orden antes de reiniciar */

static const char *TAG = "app";

QueueHandle_t g_app_events;

bool app_post(app_event_t ev)
{
    return xQueueSend(g_app_events, &ev, 0) == pdTRUE;
}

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

static void apply(bool on, proto_source_t src)
{
    if (on == relay_get()) {
        return;
    }
    ESP_LOGI(TAG, "relé %s (%s)", on ? "encendido" : "apagado", proto_source_str(src));
    relay_set(on);
    ui_show_relay(on);
    ui_wake();
    mqtt_link_publish_state(on, src);
    s_persist_pending = true;
    s_persist_at = xTaskGetTickCount() + pdMS_TO_TICKS(PERSIST_DELAY_MS);
}

static void save_now_if_pending(void)
{
    if (s_persist_pending) {
        state_store_save_relay(relay_get());
        s_persist_pending = false;
    }
}

/* Líneas de la OLED a partir del estado de la red. Se llama una vez por segundo. */
static void refresh_screen_status(void)
{
    const char *wifi;
    if (wifi_mgr_setup_active()) {
        wifi = LV_SYMBOL_SETTINGS;
    } else if (wifi_mgr_status() == WIFI_ST_UP) {
        wifi = LV_SYMBOL_WIFI;
    } else if (wifi_mgr_status() == WIFI_ST_CONNECTING) {
        wifi = LV_SYMBOL_REFRESH;
    } else {
        wifi = LV_SYMBOL_CLOSE;
    }

    link_status_t link = mqtt_link_status();
    const char *central = "";
    switch (link) {
    case LINK_CONNECTED:   central = LV_SYMBOL_OK; break;
    case LINK_ADOPTING:
    case LINK_WAIT_BUTTON: central = LV_SYMBOL_PLUS; break;
    case LINK_SEARCHING:   central = LV_SYMBOL_LOOP; break;
    case LINK_OFF:         break;
    }

    settings_t cfg;
    settings_get(&cfg);
    char top[64];
    snprintf(top, sizeof(top), "%s%s %s", wifi, central, cfg.name);
    ui_set_status(top);

    char hint[64];
    if (wifi_mgr_setup_active()) {
        snprintf(hint, sizeof(hint), "Red %s  -  192.168.4.1", wifi_mgr_setup_ssid());
        ui_set_hint(hint);
    } else if (link == LINK_WAIT_BUTTON) {
        ui_set_hint("toca para confirmar el alta");
    } else {
        ui_set_hint("toca para cambiar");
    }
}

static void handle_event(const app_event_t *ev)
{
    switch (ev->type) {
    case APP_EV_TOGGLE:
        apply(!relay_get(), ev->source);
        break;
    case APP_EV_SET:
        apply(ev->on, ev->source);
        break;
    case APP_EV_BUTTON_SHORT:
        /* Con un alta pendiente, el toque confirma el alta y no alterna la luz. */
        if (mqtt_link_try_adopt_confirm()) {
            leds_identify(0);
            ui_wake();
        } else {
            apply(!relay_get(), PROTO_SRC_BUTTON);
        }
        break;
    case APP_EV_WAKE_SCREEN:
        ui_wake();
        break;
    case APP_EV_SETUP_MODE:
        ESP_LOGI(TAG, "pulsación de 5 s: red de configuración");
        wifi_mgr_enter_setup();
        leds_identify(3);
        ui_wake();
        break;
    case APP_EV_IDENTIFY:
        leds_identify(ev->seconds);
        ui_wake();
        break;
    case APP_EV_REBOOT:
        ESP_LOGW(TAG, "reinicio ordenado por la central");
        save_now_if_pending();
        vTaskDelay(pdMS_TO_TICKS(REBOOT_DELAY_MS));
        esp_restart();
        break;
    }
}

static void control_task(void *arg)
{
    ESP_ERROR_CHECK(esp_task_wdt_add(NULL));

    TickType_t next_beat = xTaskGetTickCount();

    while (true) {
        app_event_t ev;
        if (xQueueReceive(g_app_events, &ev, pdMS_TO_TICKS(100)) == pdTRUE) {
            handle_event(&ev);
        }

        TickType_t now = xTaskGetTickCount();
        if (s_persist_pending && (int32_t)(now - s_persist_at) >= 0) {
            save_now_if_pending();
        }
        if ((int32_t)(now - next_beat) >= 0) {
            leds_heartbeat();
            refresh_screen_status();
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
    uint32_t boots = state_store_bump_reboots();
    settings_init();

    bool on = initial_relay_state();
    relay_set(on);
    ESP_LOGI(TAG, "arranque %" PRIu32 ": relé %s", boots, on ? "encendido" : "apagado");

    if (ui_init()) {
        ui_show_relay(on);
    }

    g_app_events = xQueueCreate(16, sizeof(app_event_t));
    assert(g_app_events);

    /* La red arranca después del relé y la pantalla: si falla, el interruptor sigue funcionando. */
    mqtt_link_init();
    mqtt_link_publish_state(on, PROTO_SRC_BOOT);
#if CONFIG_APP_SIM_SIN_RED
    ESP_LOGW(TAG, "red desactivada (CONFIG_APP_SIM_SIN_RED): solo para simulación");
#else
    wifi_mgr_start();
    mqtt_link_start();
#endif

    xTaskCreate(control_task, "control", 4096, NULL, 5, NULL);
    inputs_start();
}
