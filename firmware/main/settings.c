#include "settings.h"

#include <stdio.h>
#include <string.h>

#include "esp_log.h"
#include "esp_mac.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "nvs.h"

static const char *TAG = "settings";
static const char *NS = "dev";

static settings_t s_cfg;
static SemaphoreHandle_t s_lock;
static char s_id[PROTO_ID_LEN + 1];
static char s_hostname[16];

static void load_str(nvs_handle_t h, const char *key, char *dst, size_t size)
{
    size_t len = size;
    if (nvs_get_str(h, key, dst, &len) != ESP_OK) {
        dst[0] = '\0';
    }
}

static esp_err_t save_strs(const char *const *keys, const char *const *vals, size_t n)
{
    nvs_handle_t h;
    esp_err_t err = nvs_open(NS, NVS_READWRITE, &h);
    if (err != ESP_OK) {
        return err;
    }
    for (size_t i = 0; i < n && err == ESP_OK; i++) {
        err = vals[i][0] ? nvs_set_str(h, keys[i], vals[i]) : nvs_erase_key(h, keys[i]);
        if (err == ESP_ERR_NVS_NOT_FOUND) {
            err = ESP_OK; /* borrar una clave que no existía */
        }
    }
    if (err == ESP_OK) {
        err = nvs_commit(h);
    }
    nvs_close(h);
    return err;
}

void settings_init(void)
{
    s_lock = xSemaphoreCreateMutex();
    configASSERT(s_lock);

    uint8_t mac[6];
    ESP_ERROR_CHECK(esp_read_mac(mac, ESP_MAC_WIFI_STA));
    snprintf(s_id, sizeof(s_id), "%02x%02x%02x%02x%02x%02x", mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
    snprintf(s_hostname, sizeof(s_hostname), "plc-%02x%02x%02x", mac[3], mac[4], mac[5]);

    nvs_handle_t h;
    if (nvs_open(NS, NVS_READONLY, &h) == ESP_OK) {
        load_str(h, "ssid", s_cfg.ssid, sizeof(s_cfg.ssid));
        load_str(h, "pass", s_cfg.pass, sizeof(s_cfg.pass));
        load_str(h, "name", s_cfg.name, sizeof(s_cfg.name));
        load_str(h, "room", s_cfg.room, sizeof(s_cfg.room));
        load_str(h, "token", s_cfg.token, sizeof(s_cfg.token));
        load_str(h, "broker", s_cfg.broker, sizeof(s_cfg.broker));
        nvs_close(h);
    }
    /* Un valor corrupto o de otra versión no debe propagarse a la red. */
    if (!proto_token_valid(s_cfg.token)) {
        s_cfg.token[0] = '\0';
    }
    if (!proto_name_valid(s_cfg.name)) {
        snprintf(s_cfg.name, sizeof(s_cfg.name), "Interruptor %s", s_id + 6);
    }
    if (!proto_room_valid(s_cfg.room)) {
        s_cfg.room[0] = '\0';
    }
    if (!proto_broker_uri_valid(s_cfg.broker)) {
        s_cfg.broker[0] = '\0';
    }
    ESP_LOGI(TAG, "id %s, nombre \"%s\", WiFi %s, alta %s", s_id, s_cfg.name,
             s_cfg.ssid[0] ? "configurada" : "sin configurar", s_cfg.token[0] ? "sí" : "no");
}

void settings_get(settings_t *out)
{
    xSemaphoreTake(s_lock, portMAX_DELAY);
    *out = s_cfg;
    xSemaphoreGive(s_lock);
}

bool settings_has_wifi(void)
{
    xSemaphoreTake(s_lock, portMAX_DELAY);
    bool r = s_cfg.ssid[0] != '\0';
    xSemaphoreGive(s_lock);
    return r;
}

bool settings_adopted(void)
{
    xSemaphoreTake(s_lock, portMAX_DELAY);
    bool r = s_cfg.token[0] != '\0';
    xSemaphoreGive(s_lock);
    return r;
}

esp_err_t settings_save_wifi(const char *ssid, const char *pass, const char *name, const char *broker)
{
    xSemaphoreTake(s_lock, portMAX_DELAY);
    settings_t next = s_cfg;
    strlcpy(next.ssid, ssid, sizeof(next.ssid));
    strlcpy(next.pass, pass, sizeof(next.pass));
    if (name) {
        strlcpy(next.name, name, sizeof(next.name));
    }
    if (broker) {
        strlcpy(next.broker, broker, sizeof(next.broker));
    }
    const char *keys[] = {"ssid", "pass", "name", "broker"};
    const char *vals[] = {next.ssid, next.pass, next.name, next.broker};
    esp_err_t err = save_strs(keys, vals, 4);
    if (err == ESP_OK) {
        s_cfg = next;
    }
    xSemaphoreGive(s_lock);
    return err;
}

esp_err_t settings_save_adoption(const char *token, const char *name, const char *room)
{
    xSemaphoreTake(s_lock, portMAX_DELAY);
    settings_t next = s_cfg;
    strlcpy(next.token, token, sizeof(next.token));
    if (name && name[0]) {
        strlcpy(next.name, name, sizeof(next.name));
    }
    if (room && room[0]) {
        strlcpy(next.room, room, sizeof(next.room));
    }
    const char *keys[] = {"token", "name", "room"};
    const char *vals[] = {next.token, next.name, next.room};
    esp_err_t err = save_strs(keys, vals, 3);
    if (err == ESP_OK) {
        s_cfg = next;
    }
    xSemaphoreGive(s_lock);
    return err;
}

esp_err_t settings_clear_token(void)
{
    xSemaphoreTake(s_lock, portMAX_DELAY);
    const char *keys[] = {"token"};
    const char *vals[] = {""};
    esp_err_t err = save_strs(keys, vals, 1);
    if (err == ESP_OK) {
        s_cfg.token[0] = '\0';
    }
    xSemaphoreGive(s_lock);
    return err;
}

const char *settings_device_id(void)
{
    return s_id;
}

const char *settings_hostname(void)
{
    return s_hostname;
}
