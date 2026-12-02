#include "mqtt_link.h"

#include <inttypes.h>
#include <stdio.h>
#include <string.h>
#include <time.h>

#include "app_events.h"
#include "esp_app_desc.h"
#include "esp_log.h"
#include "esp_netif_ip_addr.h"
#include "esp_random.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"
#include "freertos/queue.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "mdns.h"
#include "mqtt_client.h"
#include "sdkconfig.h"
#include "settings.h"
#include "state_store.h"
#include "wifi_mgr.h"

static const char *TAG = "link";

/*
 * Concurrencia (esp-mqtt despacha los eventos con su propio cerrojo tomado):
 *  - El manejador de eventos publica con event->client y NUNCA toma s_client_lock.
 *  - El resto (tarea de control, temporizadores) NUNCA publica directamente: deja un aviso en
 *    s_tx sin bloquear, y la tarea "link_tx" publica con pub_external(). Así ni la tarea de
 *    control ni la de esp_timer (que muestrea S1 cada 5 ms) esperan a la red.
 *  - s_adopt_lock solo protege la máquina de estados del alta; nunca se publica con él tomado.
 */

#define BIT_NET_UP       BIT0
#define BIT_NET_DOWN     BIT1
#define BIT_DISCONNECTED BIT2
#define BIT_RESTART      BIT3 /* credenciales nuevas o baja: reconectar ya */

#define ANNOUNCE_EVERY_S 30
#define RESTART_FLUSH_MS 500
#define TOPIC_LEN        64
#define MSG_LEN          320

typedef enum {
    TX_STATE,
    TX_HEALTH,
    TX_ANNOUNCE,
    TX_ADOPT_CONFIRMED,
} tx_kind_t;

static EventGroupHandle_t s_ev;
static QueueHandle_t s_tx;
static SemaphoreHandle_t s_client_lock;
static SemaphoreHandle_t s_adopt_lock;
static esp_mqtt_client_handle_t s_client; /* protegido por s_client_lock */
static volatile bool s_connected;
static volatile bool s_adopt_session; /* conectado con el usuario "adopt" */
static volatile uint32_t s_attempt;
static adopt_sm_t s_adopt;
static uint32_t s_last_announce_s;

static portMUX_TYPE s_state_mux = portMUX_INITIALIZER_UNLOCKED;
static bool s_state_on;
static proto_source_t s_state_src = PROTO_SRC_BOOT;

static char s_t_status[TOPIC_LEN], s_t_info[TOPIC_LEN], s_t_state[TOPIC_LEN], s_t_health[TOPIC_LEN];
static char s_t_ack[TOPIC_LEN], s_t_cmd[TOPIC_LEN], s_t_adopt[TOPIC_LEN], s_t_adopt_reply[TOPIC_LEN];

/* Valores que el cliente usa mientras vive. */
static char s_uri[96];
static char s_pass[PROTO_TOKEN_LEN + 1];
static char s_lwt[32];

static uint32_t now_ms(void)
{
    return (uint32_t)(esp_timer_get_time() / 1000);
}

static int64_t unix_ts(void)
{
    time_t t = time(NULL);
    return t > 1700000000 ? (int64_t)t : 0; /* sin hora válida todavía (SNTP llega con la issue #11) */
}

/* ------------------------------------------------------------------ construir mensajes */

static int build_state(char *buf, size_t size)
{
    bool on;
    proto_source_t src;
    taskENTER_CRITICAL(&s_state_mux);
    on = s_state_on;
    src = s_state_src;
    taskEXIT_CRITICAL(&s_state_mux);
    return proto_build_state(buf, size, on, src, unix_ts());
}

static int build_info(char *buf, size_t size)
{
    settings_t cfg;
    settings_get(&cfg);
    char ip[16];
    wifi_mgr_ip(ip, sizeof(ip));
    proto_info_t info = {
        .id = settings_device_id(),
        .name = cfg.name,
        .room = cfg.room,
        .fw = esp_app_get_description()->version,
        .ip = ip,
    };
    return proto_build_info(buf, size, &info);
}

static const char *reset_reason_str(void)
{
    switch (esp_reset_reason()) {
    case ESP_RST_POWERON:  return "power_on";
    case ESP_RST_SW:       return "software";
    case ESP_RST_PANIC:    return "panic";
    case ESP_RST_INT_WDT:
    case ESP_RST_TASK_WDT:
    case ESP_RST_WDT:      return "watchdog";
    case ESP_RST_BROWNOUT: return "brownout";
    case ESP_RST_DEEPSLEEP:return "deep_sleep";
    case ESP_RST_EXT:      return "external";
    default:               return "unknown";
    }
}

/* ------------------------------------------------------------------ publicar */

/* Desde el manejador de eventos (tarea MQTT). */
static void pub_in_handler(esp_mqtt_client_handle_t c, const char *topic, const char *data, int len, int qos, int retain)
{
    if (len < 0) {
        ESP_LOGE(TAG, "mensaje demasiado grande para %s", topic);
        return;
    }
    esp_mqtt_client_enqueue(c, topic, data, len, qos, retain, true);
}

/* Solo desde la tarea link_tx. need_adopted: true = sesión con alta, false = sesión de adopción. */
static void pub_external(bool need_adopted, const char *topic, const char *data, int len, int qos, int retain)
{
    if (len < 0) {
        ESP_LOGE(TAG, "mensaje demasiado grande para %s", topic);
        return;
    }
    xSemaphoreTake(s_client_lock, portMAX_DELAY);
    if (s_client && s_connected && s_adopt_session != need_adopted) {
        if (esp_mqtt_client_enqueue(s_client, topic, data, len, qos, retain, true) < 0) {
            ESP_LOGW(TAG, "no se pudo encolar en %s", topic);
        }
    }
    xSemaphoreGive(s_client_lock);
}

/* ------------------------------------------------------------------ órdenes y alta */

static void handle_cmd(esp_mqtt_client_handle_t c, const char *data, int len)
{
    proto_cmd_t cmd;
    proto_err_t err = proto_parse_cmd(data, (size_t)len, &cmd);
    const char *error = proto_err_str(err);
    bool restart = false;

    if (err == PROTO_OK) {
        app_event_t ev = {.source = PROTO_SRC_REMOTE};
        switch (cmd.op) {
        case PROTO_OP_SET:
            ev.type = APP_EV_SET;
            ev.on = cmd.on;
            error = app_post(ev) ? NULL : "busy";
            break;
        case PROTO_OP_TOGGLE:
            ev.type = APP_EV_TOGGLE;
            error = app_post(ev) ? NULL : "busy";
            break;
        case PROTO_OP_IDENTIFY:
            ev.type = APP_EV_IDENTIFY;
            ev.seconds = cmd.seconds;
            error = app_post(ev) ? NULL : "busy";
            break;
        case PROTO_OP_REBOOT:
            ev.type = APP_EV_REBOOT;
            error = app_post(ev) ? NULL : "busy";
            break;
        case PROTO_OP_OTA:
            error = "invalid_op"; /* llega con la issue #10 */
            break;
        case PROTO_OP_UNADOPT:
            error = settings_clear_token() == ESP_OK ? NULL : "busy";
            restart = error == NULL;
            break;
        }
    }

    char buf[96];
    pub_in_handler(c, s_t_ack, buf, proto_build_ack(buf, sizeof(buf), cmd.cid, error), 1, 0);
    if (restart) {
        ESP_LOGW(TAG, "baja ordenada por la central: vuelve al modo de alta");
        char st[32];
        pub_in_handler(c, s_t_status, st, proto_build_status(st, sizeof(st), false), 1, 1);
        xEventGroupSetBits(s_ev, BIT_RESTART);
    }
}

static void handle_adopt_reply(const char *data, int len)
{
    proto_adopt_reply_t r;
    if (proto_parse_adopt_reply(data, (size_t)len, &r) != PROTO_OK) {
        ESP_LOGW(TAG, "respuesta de alta inválida");
        return;
    }
    switch (r.op) {
    case PROTO_ADOPT_CONFIRM: {
        xSemaphoreTake(s_adopt_lock, portMAX_DELAY);
        adopt_sm_request_confirm(&s_adopt, now_ms());
        xSemaphoreGive(s_adopt_lock);
        ESP_LOGI(TAG, "alta aprobada en la central: pulsa la tapa para confirmar");
        uint16_t secs = CONFIG_APP_ADOPT_CONFIRM_S > 60 ? 60 : CONFIG_APP_ADOPT_CONFIRM_S;
        app_post((app_event_t){.type = APP_EV_IDENTIFY, .seconds = secs});
        break;
    }
    case PROTO_ADOPT_CREDENTIALS: {
        xSemaphoreTake(s_adopt_lock, portMAX_DELAY);
        bool confirmed = s_adopt.phase == ADOPT_CONFIRMED;
        xSemaphoreGive(s_adopt_lock);
        /* Sin la pulsación física no se acepta ningún token, venga de donde venga. */
        if (!confirmed) {
            ESP_LOGW(TAG, "credenciales sin confirmación física: ignoradas");
            return;
        }
        if (settings_save_adoption(r.token, r.name, r.room) == ESP_OK) {
            ESP_LOGI(TAG, "alta completada");
            xEventGroupSetBits(s_ev, BIT_RESTART);
        } else {
            ESP_LOGE(TAG, "no se pudo guardar el token");
        }
        memset(&r, 0, sizeof(r));
        break;
    }
    case PROTO_ADOPT_REJECT:
        xSemaphoreTake(s_adopt_lock, portMAX_DELAY);
        adopt_sm_init(&s_adopt, CONFIG_APP_ADOPT_CONFIRM_S * 1000);
        xSemaphoreGive(s_adopt_lock);
        ESP_LOGW(TAG, "la central rechazó el alta");
        break;
    }
}

/* c != NULL: desde el manejador de eventos; NULL: desde la tarea link_tx. */
static void announce(esp_mqtt_client_handle_t c)
{
    settings_t cfg;
    settings_get(&cfg);
    char buf[160];
    int n = proto_build_adopt_announce(buf, sizeof(buf), cfg.name, esp_app_get_description()->version);
    if (c) {
        pub_in_handler(c, s_t_adopt, buf, n, 1, 0);
    } else {
        pub_external(false, s_t_adopt, buf, n, 1, 0);
    }
    s_last_announce_s = now_ms() / 1000;
}

/* ------------------------------------------------------------------ eventos MQTT */

static bool topic_is(const esp_mqtt_event_handle_t e, const char *topic)
{
    size_t n = strlen(topic);
    return (size_t)e->topic_len == n && memcmp(e->topic, topic, n) == 0;
}

static void on_connected(esp_mqtt_client_handle_t c)
{
    char buf[MSG_LEN];
    if (s_adopt_session) {
        ESP_LOGI(TAG, "conectado sin alta: anunciándose");
        esp_mqtt_client_subscribe_single(c, s_t_adopt_reply, 1);
        announce(c);
        return;
    }
    ESP_LOGI(TAG, "conectado a la central");
    pub_in_handler(c, s_t_status, buf, proto_build_status(buf, sizeof(buf), true), 1, 1);
    pub_in_handler(c, s_t_info, buf, build_info(buf, sizeof(buf)), 1, 1);
    pub_in_handler(c, s_t_state, buf, build_state(buf, sizeof(buf)), 1, 1);
    esp_mqtt_client_subscribe_single(c, s_t_cmd, 1);
}

static void on_mqtt_event(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    esp_mqtt_event_handle_t e = data;
    switch ((esp_mqtt_event_id_t)id) {
    case MQTT_EVENT_CONNECTED:
        s_connected = true;
        s_attempt = 0;
        on_connected(e->client);
        break;
    case MQTT_EVENT_DISCONNECTED:
        s_connected = false;
        xEventGroupSetBits(s_ev, BIT_DISCONNECTED);
        break;
    case MQTT_EVENT_ERROR:
        if (e->error_handle && e->error_handle->error_type == MQTT_ERROR_TYPE_CONNECTION_REFUSED) {
            ESP_LOGW(TAG, "la central rechazó la conexión (código %d): ¿token revocado?",
                     e->error_handle->connect_return_code);
        }
        break;
    case MQTT_EVENT_DATA:
        /* Solo mensajes completos: las órdenes son pequeñas; uno partido se descarta. */
        if (e->current_data_offset != 0 || e->data_len != e->total_data_len) {
            ESP_LOGW(TAG, "mensaje fragmentado descartado (%d bytes)", e->total_data_len);
            break;
        }
        if (!s_adopt_session && topic_is(e, s_t_cmd)) {
            handle_cmd(e->client, e->data, e->data_len);
        } else if (s_adopt_session && topic_is(e, s_t_adopt_reply)) {
            handle_adopt_reply(e->data, e->data_len);
        }
        break;
    default:
        break;
    }
}

/* ------------------------------------------------------------------ temporizadores */

static void tx_post(tx_kind_t kind)
{
    if (xQueueSend(s_tx, &kind, 0) != pdTRUE) {
        ESP_LOGW(TAG, "cola de salida llena (%d)", kind);
    }
}

static void send_health(void)
{
    char buf[MSG_LEN];
    proto_health_t h = {
        .uptime_s = (uint32_t)(esp_timer_get_time() / 1000000),
        .rssi = (int8_t)wifi_mgr_rssi(),
        .heap_free = esp_get_free_heap_size(),
        .reboots = state_store_reboots(),
        .reset_reason = reset_reason_str(),
        .ts = unix_ts(),
    };
    pub_external(true, s_t_health, buf, proto_build_health(buf, sizeof(buf), &h), 0, 0);
}

static void adopt_tick_cb(void *arg)
{
    if (!s_connected || !s_adopt_session) {
        return;
    }
    xSemaphoreTake(s_adopt_lock, portMAX_DELAY);
    bool expired = adopt_sm_tick(&s_adopt, now_ms());
    bool idle = s_adopt.phase == ADOPT_IDLE;
    xSemaphoreGive(s_adopt_lock);
    if (expired) {
        ESP_LOGW(TAG, "el alta caducó (sin pulsación o sin credenciales): se anuncia de nuevo");
    }
    if (expired || (idle && now_ms() / 1000 - s_last_announce_s >= ANNOUNCE_EVERY_S)) {
        tx_post(TX_ANNOUNCE);
    }
}

static void health_cb(void *arg)
{
    tx_post(TX_HEALTH);
}

static void tx_task(void *arg)
{
    tx_kind_t kind;
    char buf[MSG_LEN];
    for (;;) {
        if (xQueueReceive(s_tx, &kind, portMAX_DELAY) != pdTRUE) {
            continue;
        }
        switch (kind) {
        case TX_STATE:
            pub_external(true, s_t_state, buf, build_state(buf, sizeof(buf)), 1, 1);
            break;
        case TX_HEALTH:
            send_health();
            break;
        case TX_ANNOUNCE:
            announce(NULL);
            break;
        case TX_ADOPT_CONFIRMED:
            pub_external(false, s_t_adopt, buf, proto_build_adopt_confirmed(buf, sizeof(buf)), 1, 0);
            break;
        }
    }
}

/* ------------------------------------------------------------------ tarea de conexión */

static bool resolve_broker(char *uri, size_t size)
{
    settings_t cfg;
    settings_get(&cfg);
    if (cfg.broker[0]) {
        strlcpy(uri, cfg.broker, size);
        return true;
    }
    if (CONFIG_APP_MQTT_BROKER_URI[0]) {
        strlcpy(uri, CONFIG_APP_MQTT_BROKER_URI, size);
        return true;
    }
    mdns_result_t *res = NULL;
    if (mdns_query_ptr("_mqtt", "_tcp", 3000, 8, &res) != ESP_OK) {
        return false;
    }
    bool found = false;
    for (mdns_result_t *r = res; r && !found; r = r->next) {
        bool central = false;
        for (size_t i = 0; i < r->txt_count; i++) {
            if (r->txt[i].key && strcmp(r->txt[i].key, "role") == 0 && r->txt[i].value &&
                strcmp(r->txt[i].value, "plc-central") == 0) {
                central = true;
            }
        }
        for (mdns_ip_addr_t *a = r->addr; central && a; a = a->next) {
            if (a->addr.type == ESP_IPADDR_TYPE_V4) {
                snprintf(uri, size, "mqtt://" IPSTR ":%u", IP2STR(&a->addr.u_addr.ip4), r->port);
                found = true;
                break;
            }
        }
    }
    mdns_query_results_free(res);
    return found;
}

static bool client_start(void)
{
    settings_t cfg;
    settings_get(&cfg);
    bool adopted = cfg.token[0] != '\0';
    strlcpy(s_pass, adopted ? cfg.token : "adopt", sizeof(s_pass));

    esp_mqtt_client_config_t mc = {
        .broker.address.uri = s_uri,
        .credentials = {
            .client_id = settings_device_id(),
            .username = adopted ? settings_device_id() : "adopt",
            .authentication.password = s_pass,
        },
        .session = {
            .keepalive = 30,
            .disable_clean_session = adopted,
        },
        .network.disable_auto_reconnect = true,
    };
    if (adopted) {
        proto_build_status(s_lwt, sizeof(s_lwt), false);
        mc.session.last_will.topic = s_t_status;
        mc.session.last_will.msg = s_lwt;
        mc.session.last_will.qos = 1;
        mc.session.last_will.retain = 1;
    }

    esp_mqtt_client_handle_t c = esp_mqtt_client_init(&mc);
    memset(s_pass, 0, sizeof(s_pass)); /* el cliente guarda su propia copia */
    memset(&cfg, 0, sizeof(cfg));
    if (!c) {
        return false;
    }
    esp_mqtt_client_register_event(c, ESP_EVENT_ANY_ID, on_mqtt_event, NULL);
    s_adopt_session = !adopted;
    xSemaphoreTake(s_adopt_lock, portMAX_DELAY);
    adopt_sm_init(&s_adopt, CONFIG_APP_ADOPT_CONFIRM_S * 1000);
    xSemaphoreGive(s_adopt_lock);

    xSemaphoreTake(s_client_lock, portMAX_DELAY);
    s_client = c;
    xSemaphoreGive(s_client_lock);
    if (esp_mqtt_client_start(c) != ESP_OK) {
        xSemaphoreTake(s_client_lock, portMAX_DELAY);
        s_client = NULL;
        xSemaphoreGive(s_client_lock);
        esp_mqtt_client_destroy(c);
        return false;
    }
    ESP_LOGI(TAG, "conectando a %s (%s)", s_uri, adopted ? "con alta" : "sin alta");
    return true;
}

static void client_stop(void)
{
    xSemaphoreTake(s_client_lock, portMAX_DELAY);
    esp_mqtt_client_handle_t c = s_client;
    s_client = NULL;
    s_connected = false;
    xSemaphoreGive(s_client_lock);
    if (c) {
        esp_mqtt_client_stop(c);
        esp_mqtt_client_destroy(c);
    }
}

static void wait_backoff(void)
{
    uint32_t ms = proto_backoff_ms(s_attempt++, esp_random());
    ESP_LOGI(TAG, "nuevo intento en %" PRIu32 " ms", ms);
    /* Un cambio de credenciales corta la espera. */
    xEventGroupWaitBits(s_ev, BIT_RESTART, pdFALSE, pdFALSE, pdMS_TO_TICKS(ms));
}

static void link_task(void *arg)
{
    for (;;) {
        xEventGroupWaitBits(s_ev, BIT_NET_UP, pdFALSE, pdTRUE, portMAX_DELAY);
        xEventGroupClearBits(s_ev, BIT_RESTART | BIT_DISCONNECTED);

        if (!resolve_broker(s_uri, sizeof(s_uri))) {
            ESP_LOGW(TAG, "no se encontró la central (mDNS _mqtt._tcp role=plc-central)");
            wait_backoff();
            continue;
        }
        if (!client_start()) {
            wait_backoff();
            continue;
        }
        EventBits_t b = xEventGroupWaitBits(s_ev, BIT_DISCONNECTED | BIT_RESTART | BIT_NET_DOWN,
                                            pdFALSE, pdFALSE, portMAX_DELAY);
        if (b & BIT_RESTART) {
            /* Deja salir el ack y el status recién encolados antes de cerrar. */
            vTaskDelay(pdMS_TO_TICKS(RESTART_FLUSH_MS));
        }
        client_stop();
        if (b & BIT_RESTART) {
            s_attempt = 0;
        } else if (b & BIT_DISCONNECTED) {
            wait_backoff();
        }
        /* BIT_NET_DOWN: se espera a que vuelva la red al inicio del bucle. */
    }
}

/* ------------------------------------------------------------------ API */

void mqtt_link_init(void)
{
    s_ev = xEventGroupCreate();
    s_client_lock = xSemaphoreCreateMutex();
    s_adopt_lock = xSemaphoreCreateMutex();
    s_tx = xQueueCreate(8, sizeof(tx_kind_t));
    configASSERT(s_ev && s_client_lock && s_adopt_lock && s_tx);
    adopt_sm_init(&s_adopt, CONFIG_APP_ADOPT_CONFIRM_S * 1000);

    const char *id = settings_device_id();
    proto_topic_dev(s_t_status, TOPIC_LEN, id, "status");
    proto_topic_dev(s_t_info, TOPIC_LEN, id, "info");
    proto_topic_dev(s_t_state, TOPIC_LEN, id, "state");
    proto_topic_dev(s_t_health, TOPIC_LEN, id, "health");
    proto_topic_dev(s_t_ack, TOPIC_LEN, id, "ack");
    proto_topic_dev(s_t_cmd, TOPIC_LEN, id, "cmd");
    proto_topic_adopt(s_t_adopt, TOPIC_LEN, id, false);
    proto_topic_adopt(s_t_adopt_reply, TOPIC_LEN, id, true);
}

void mqtt_link_start(void)
{
    ESP_ERROR_CHECK(mdns_init());
    ESP_ERROR_CHECK(mdns_hostname_set(settings_hostname()));

    const esp_timer_create_args_t health = {.callback = health_cb, .name = "health"};
    esp_timer_handle_t th;
    ESP_ERROR_CHECK(esp_timer_create(&health, &th));
    ESP_ERROR_CHECK(esp_timer_start_periodic(th, (uint64_t)CONFIG_APP_HEALTH_PERIOD_S * 1000000));

    const esp_timer_create_args_t tick = {.callback = adopt_tick_cb, .name = "adopt"};
    esp_timer_handle_t ta;
    ESP_ERROR_CHECK(esp_timer_create(&tick, &ta));
    ESP_ERROR_CHECK(esp_timer_start_periodic(ta, 1000 * 1000));

    xTaskCreate(link_task, "link", 4096, NULL, 4, NULL);
    xTaskCreate(tx_task, "link_tx", 4096, NULL, 3, NULL);
}

void mqtt_link_network_up(void)
{
    xEventGroupClearBits(s_ev, BIT_NET_DOWN);
    xEventGroupSetBits(s_ev, BIT_NET_UP);
}

void mqtt_link_network_down(void)
{
    xEventGroupClearBits(s_ev, BIT_NET_UP);
    xEventGroupSetBits(s_ev, BIT_NET_DOWN);
}

void mqtt_link_publish_state(bool on, proto_source_t src)
{
    taskENTER_CRITICAL(&s_state_mux);
    s_state_on = on;
    s_state_src = src;
    taskEXIT_CRITICAL(&s_state_mux);
    tx_post(TX_STATE);
}

bool mqtt_link_try_adopt_confirm(void)
{
    xSemaphoreTake(s_adopt_lock, portMAX_DELAY);
    bool ok = adopt_sm_button(&s_adopt, now_ms());
    xSemaphoreGive(s_adopt_lock);
    if (ok) {
        ESP_LOGI(TAG, "alta confirmada con la tapa");
        tx_post(TX_ADOPT_CONFIRMED);
    }
    return ok;
}

link_status_t mqtt_link_status(void)
{
    if (!s_connected) {
        return wifi_mgr_status() == WIFI_ST_UP ? LINK_SEARCHING : LINK_OFF;
    }
    if (!s_adopt_session) {
        return LINK_CONNECTED;
    }
    xSemaphoreTake(s_adopt_lock, portMAX_DELAY);
    bool waiting = adopt_sm_waiting(&s_adopt, now_ms());
    xSemaphoreGive(s_adopt_lock);
    return waiting ? LINK_WAIT_BUTTON : LINK_ADOPTING;
}
