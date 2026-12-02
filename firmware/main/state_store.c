#include "state_store.h"

#include "esp_log.h"
#include "nvs.h"
#include "nvs_flash.h"

static const char *TAG = "store";
static const char *NS = "plc";
static const char *KEY_RELAY = "relay";
static const char *KEY_REBOOTS = "reboots";
static uint32_t s_reboots;

void state_store_init(void)
{
    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_LOGW(TAG, "NVS inválida (%s): se borra", esp_err_to_name(err));
        ESP_ERROR_CHECK(nvs_flash_erase());
        err = nvs_flash_init();
    }
    ESP_ERROR_CHECK(err);
}

bool state_store_load_relay(bool fallback)
{
    nvs_handle_t h;
    if (nvs_open(NS, NVS_READONLY, &h) != ESP_OK) {
        return fallback;
    }
    uint8_t v = fallback ? 1 : 0;
    esp_err_t err = nvs_get_u8(h, KEY_RELAY, &v);
    nvs_close(h);
    if (err != ESP_OK && err != ESP_ERR_NVS_NOT_FOUND) {
        ESP_LOGW(TAG, "lectura fallida: %s", esp_err_to_name(err));
    }
    return v != 0;
}

void state_store_save_relay(bool on)
{
    nvs_handle_t h;
    esp_err_t err = nvs_open(NS, NVS_READWRITE, &h);
    if (err == ESP_OK) {
        err = nvs_set_u8(h, KEY_RELAY, on ? 1 : 0);
        if (err == ESP_OK) {
            err = nvs_commit(h);
        }
        nvs_close(h);
    }
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "no se pudo guardar el estado: %s", esp_err_to_name(err));
    }
}

uint32_t state_store_bump_reboots(void)
{
    nvs_handle_t h;
    if (nvs_open(NS, NVS_READWRITE, &h) != ESP_OK) {
        return 0;
    }
    uint32_t n = 0;
    nvs_get_u32(h, KEY_REBOOTS, &n); /* si no existe, empieza en 0 */
    n++;
    if (nvs_set_u32(h, KEY_REBOOTS, n) == ESP_OK) {
        nvs_commit(h);
    }
    nvs_close(h);
    s_reboots = n;
    return n;
}

uint32_t state_store_reboots(void)
{
    return s_reboots;
}
