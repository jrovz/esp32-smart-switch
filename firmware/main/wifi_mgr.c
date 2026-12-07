#include "wifi_mgr.h"

#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "cJSON.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "mqtt_link.h"
#include "prov_portal.h"
#include "proto.h"
#include "sdkconfig.h"
#include "settings.h"

static const char *TAG = "wifi";

typedef enum {
    CMD_CONNECT,       /* (re)intentar conectar a la red guardada */
    CMD_ENTER_SETUP,
    CMD_EXIT_SETUP,
    CMD_NEW_CREDENTIALS,
} wifi_cmd_t;

static QueueHandle_t s_cmds;
static esp_netif_t *s_sta;
static esp_timer_handle_t s_retry_timer;
static esp_timer_handle_t s_setup_timer;
static volatile wifi_status_t s_status = WIFI_ST_OFF;
static volatile bool s_setup;
static volatile int s_rssi;
static uint32_t s_attempt;
static char s_setup_ssid[16];

static void post_cmd(wifi_cmd_t cmd)
{
    if (!s_cmds) {
        return; /* red sin arrancar (CONFIG_APP_SIM_SIN_RED) */
    }
    if (xQueueSend(s_cmds, &cmd, 0) != pdTRUE) {
        ESP_LOGW(TAG, "cola de órdenes llena (%d)", cmd);
    }
}

static void schedule_retry(void)
{
    uint32_t wait = proto_backoff_ms(s_attempt++, esp_random());
    ESP_LOGI(TAG, "reintento en %" PRIu32 " ms", wait);
    esp_timer_stop(s_retry_timer);
    esp_timer_start_once(s_retry_timer, (uint64_t)wait * 1000);
}

static void on_event(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        bool had_ip = s_status == WIFI_ST_UP;
        s_status = settings_has_wifi() ? WIFI_ST_CONNECTING : WIFI_ST_OFF;
        s_rssi = 0;
        if (had_ip) {
            mqtt_link_network_down();
        }
        /* En la red de configuración no se reintenta: el escaneo necesita la radio libre. */
        if (!s_setup && settings_has_wifi()) {
            schedule_retry();
        }
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        const ip_event_got_ip_t *ev = data;
        ESP_LOGI(TAG, "conectado, IP " IPSTR, IP2STR(&ev->ip_info.ip));
        s_status = WIFI_ST_UP;
        s_attempt = 0;
        mqtt_link_network_up();
    }
}

static void retry_cb(void *arg)
{
    post_cmd(CMD_CONNECT);
}

static void setup_timeout_cb(void *arg)
{
    post_cmd(CMD_EXIT_SETUP);
}

static void apply_sta_config(void)
{
    settings_t cfg;
    settings_get(&cfg);
    wifi_config_t wc = {0};
    strlcpy((char *)wc.sta.ssid, cfg.ssid, sizeof(wc.sta.ssid));
    strlcpy((char *)wc.sta.password, cfg.pass, sizeof(wc.sta.password));
    /* Red abierta solo si no hay contraseña; si la hay, como mínimo WPA2. */
    wc.sta.threshold.authmode = cfg.pass[0] ? WIFI_AUTH_WPA2_PSK : WIFI_AUTH_OPEN;
    wc.sta.pmf_cfg.capable = true;
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wc));
}

static void do_connect(void)
{
    if (s_setup || !settings_has_wifi() || s_status == WIFI_ST_UP) {
        return;
    }
    s_status = WIFI_ST_CONNECTING;
    esp_err_t err = esp_wifi_connect();
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "esp_wifi_connect: %s", esp_err_to_name(err));
        schedule_retry();
    }
}

static void do_enter_setup(void)
{
    if (!s_setup) {
        ESP_LOGI(TAG, "abriendo la red de configuración %s", s_setup_ssid);
        s_setup = true;
        esp_timer_stop(s_retry_timer);
        esp_wifi_disconnect(); /* la radio queda libre para el AP y el escaneo */

        wifi_config_t ap = {0};
        strlcpy((char *)ap.ap.ssid, s_setup_ssid, sizeof(ap.ap.ssid));
        ap.ap.ssid_len = strlen(s_setup_ssid);
        ap.ap.channel = 1;
        ap.ap.max_connection = 2;
        ap.ap.authmode = WIFI_AUTH_OPEN; /* se abre con presencia física y se cierra sola */
        ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_APSTA));
        ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_AP, &ap));
        prov_portal_start();
    }
    /* Con credenciales, la red se cierra sola; sin ellas, se queda abierta. */
    esp_timer_stop(s_setup_timer);
    if (settings_has_wifi()) {
        esp_timer_start_once(s_setup_timer, (uint64_t)CONFIG_APP_SETUP_AP_TIMEOUT_MIN * 60 * 1000000);
    }
}

static void do_exit_setup(void)
{
    if (!s_setup) {
        return;
    }
    if (!settings_has_wifi()) {
        ESP_LOGW(TAG, "sin WiFi configurada: la red de configuración sigue abierta");
        return;
    }
    ESP_LOGI(TAG, "cerrando la red de configuración");
    esp_timer_stop(s_setup_timer);
    prov_portal_stop();
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    s_setup = false;
    s_attempt = 0;
    do_connect();
}

static void wifi_task(void *arg)
{
    wifi_cmd_t cmd;
    for (;;) {
        if (xQueueReceive(s_cmds, &cmd, portMAX_DELAY) != pdTRUE) {
            continue;
        }
        switch (cmd) {
        case CMD_CONNECT:
            do_connect();
            break;
        case CMD_ENTER_SETUP:
            do_enter_setup();
            break;
        case CMD_EXIT_SETUP:
            do_exit_setup();
            break;
        case CMD_NEW_CREDENTIALS:
            if (s_status == WIFI_ST_UP || s_status == WIFI_ST_CONNECTING) {
                esp_wifi_disconnect();
            }
            s_status = WIFI_ST_CONNECTING;
            apply_sta_config();
            /* Deja tiempo a la página para enviar la respuesta antes de apagar el AP. */
            vTaskDelay(pdMS_TO_TICKS(2000));
            do_exit_setup();
            break;
        }
    }
}

void wifi_mgr_start(void)
{
    snprintf(s_setup_ssid, sizeof(s_setup_ssid), "PLC-%s", settings_hostname() + 4);

    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    s_sta = esp_netif_create_default_wifi_sta();
    esp_netif_create_default_wifi_ap();
    ESP_ERROR_CHECK(esp_netif_set_hostname(s_sta, settings_hostname()));

    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init));
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM)); /* las credenciales viven en settings */
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, WIFI_EVENT_STA_DISCONNECTED, on_event, NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, on_event, NULL));

    const esp_timer_create_args_t retry = {.callback = retry_cb, .name = "wifi_retry"};
    ESP_ERROR_CHECK(esp_timer_create(&retry, &s_retry_timer));
    const esp_timer_create_args_t setup = {.callback = setup_timeout_cb, .name = "wifi_setup"};
    ESP_ERROR_CHECK(esp_timer_create(&setup, &s_setup_timer));

    s_cmds = xQueueCreate(8, sizeof(wifi_cmd_t));
    configASSERT(s_cmds);
    xTaskCreate(wifi_task, "wifi", 4096, NULL, 4, NULL);

    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_start());

    if (settings_has_wifi()) {
        apply_sta_config();
        post_cmd(CMD_CONNECT);
    } else {
        ESP_LOGW(TAG, "sin WiFi configurada");
        post_cmd(CMD_ENTER_SETUP);
    }
}

void wifi_mgr_enter_setup(void)
{
    post_cmd(CMD_ENTER_SETUP);
}

void wifi_mgr_credentials_changed(void)
{
    post_cmd(CMD_NEW_CREDENTIALS);
}

wifi_status_t wifi_mgr_status(void)
{
    return s_status;
}

bool wifi_mgr_setup_active(void)
{
    return s_setup;
}

const char *wifi_mgr_setup_ssid(void)
{
    return s_setup_ssid;
}

void wifi_mgr_ip(char *buf, size_t size)
{
    esp_netif_ip_info_t ip;
    if (s_status == WIFI_ST_UP && esp_netif_get_ip_info(s_sta, &ip) == ESP_OK) {
        snprintf(buf, size, IPSTR, IP2STR(&ip.ip));
    } else if (size) {
        buf[0] = '\0';
    }
}

int wifi_mgr_rssi(void)
{
    wifi_ap_record_t ap;
    if (s_status == WIFI_ST_UP && esp_wifi_sta_get_ap_info(&ap) == ESP_OK) {
        s_rssi = ap.rssi;
    }
    return s_rssi;
}

esp_err_t wifi_mgr_scan_json(char *buf, size_t size)
{
    esp_err_t err = esp_wifi_scan_start(NULL, true);
    if (err != ESP_OK) {
        return err;
    }
    uint16_t n = 20;
    wifi_ap_record_t *recs = calloc(n, sizeof(*recs));
    if (!recs) {
        esp_wifi_clear_ap_list();
        return ESP_ERR_NO_MEM;
    }
    err = esp_wifi_scan_get_ap_records(&n, recs);
    cJSON *arr = cJSON_CreateArray();
    for (uint16_t i = 0; err == ESP_OK && arr && i < n; i++) {
        if (recs[i].ssid[0] == '\0') {
            continue; /* redes ocultas */
        }
        cJSON *o = cJSON_CreateObject();
        cJSON_AddStringToObject(o, "ssid", (const char *)recs[i].ssid);
        cJSON_AddNumberToObject(o, "rssi", recs[i].rssi);
        cJSON_AddBoolToObject(o, "secure", recs[i].authmode != WIFI_AUTH_OPEN);
        cJSON_AddItemToArray(arr, o);
    }
    free(recs);
    if (err == ESP_OK && (!arr || !cJSON_PrintPreallocated(arr, buf, (int)size, false))) {
        err = ESP_ERR_NO_MEM;
    }
    cJSON_Delete(arr);
    return err;
}
