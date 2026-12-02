#include "prov_portal.h"

#include <stdlib.h>
#include <string.h>

#include "cJSON.h"
#include "esp_http_server.h"
#include "esp_log.h"
#include "proto.h"
#include "settings.h"
#include "wifi_mgr.h"

static const char *TAG = "portal";

#define BODY_MAX 512

static httpd_handle_t s_server;

/* Página única. Los SSID se pintan con textContent (nunca innerHTML): un nombre de red
 * malicioso no puede inyectar HTML. */
static const char PAGE[] =
    "<!doctype html><html lang=es><head><meta charset=utf-8>"
    "<meta name=viewport content='width=device-width,initial-scale=1'>"
    "<title>Configurar interruptor</title><style>"
    "body{font-family:system-ui,sans-serif;margin:0;padding:16px;background:#10141a;color:#e8edf2}"
    "main{max-width:420px;margin:auto}h1{font-size:1.3em}label{display:block;margin:14px 0 4px}"
    "input,select,button{width:100%;box-sizing:border-box;padding:10px;font-size:1em;border-radius:8px;"
    "border:1px solid #4a5664;background:#1c232d;color:inherit}"
    "button{margin-top:20px;background:#f2b01e;color:#10141a;border:0;font-weight:600}"
    "small{color:#8a96a3}"
    "</style></head><body><main>"
    "<h1>Configurar interruptor</h1><small id=id></small>"
    "<form method=post action=/save>"
    "<label for=net>Red WiFi</label><select id=net><option>Buscando redes...</option></select>"
    "<label for=ssid>Nombre de la red (SSID)</label><input id=ssid name=ssid maxlength=32 required>"
    "<label for=pass>Contraseña</label><input id=pass name=pass type=password maxlength=64>"
    "<label for=name>Nombre del interruptor</label><input id=name name=name maxlength=31>"
    "<label for=broker>Broker MQTT fijo (opcional)</label>"
    "<input id=broker name=broker maxlength=95 placeholder='vacío: buscar la central'>"
    "<button>Guardar y conectar</button></form></main><script>"
    "const $=x=>document.getElementById(x);"
    "fetch('/info').then(r=>r.json()).then(i=>{$('id').textContent='Equipo '+i.id;"
    "$('name').value=i.name;$('broker').value=i.broker});"
    "fetch('/scan').then(r=>r.json()).then(l=>{const net=$('net');net.textContent='';"
    "let o=document.createElement('option');o.textContent='Elige una red...';o.value='';net.append(o);"
    "l.sort((a,b)=>b.rssi-a.rssi).forEach(n=>{let o=document.createElement('option');"
    "o.value=n.ssid;o.textContent=n.ssid+(n.secure?' \\u{1F512}':'')+' ('+n.rssi+' dBm)';net.append(o)})})"
    ".catch(()=>{$('net').firstChild.textContent='No se pudo buscar: escribe el nombre'});"
    "$('net').onchange=e=>{if(e.target.value)$('ssid').value=e.target.value};"
    "</script></body></html>";

static const char SAVED[] =
    "<!doctype html><html lang=es><head><meta charset=utf-8>"
    "<meta name=viewport content='width=device-width,initial-scale=1'><title>Guardado</title></head>"
    "<body style='font-family:system-ui;padding:16px'><h1>Guardado</h1>"
    "<p>El interruptor se conectará a la red elegida. Esta red de configuración se cerrará en unos segundos.</p>"
    "</body></html>";

static esp_err_t send_error(httpd_req_t *req, const char *msg)
{
    httpd_resp_set_status(req, "400 Bad Request");
    httpd_resp_set_type(req, "text/plain; charset=utf-8");
    return httpd_resp_sendstr(req, msg);
}

static esp_err_t page_get(httpd_req_t *req)
{
    httpd_resp_set_type(req, "text/html; charset=utf-8");
    httpd_resp_set_hdr(req, "Cache-Control", "no-store");
    return httpd_resp_send(req, PAGE, sizeof(PAGE) - 1);
}

static esp_err_t info_get(httpd_req_t *req)
{
    settings_t cfg;
    settings_get(&cfg);
    cJSON *o = cJSON_CreateObject();
    if (!o) {
        return httpd_resp_send_500(req);
    }
    cJSON_AddStringToObject(o, "id", settings_device_id());
    cJSON_AddStringToObject(o, "name", cfg.name);
    cJSON_AddStringToObject(o, "broker", cfg.broker);
    char *json = cJSON_PrintUnformatted(o);
    cJSON_Delete(o);
    if (!json) {
        return httpd_resp_send_500(req);
    }
    httpd_resp_set_type(req, "application/json");
    esp_err_t r = httpd_resp_sendstr(req, json);
    cJSON_free(json);
    return r;
}

static esp_err_t scan_get(httpd_req_t *req)
{
    char *buf = malloc(2048);
    if (!buf) {
        return httpd_resp_send_500(req);
    }
    esp_err_t err = wifi_mgr_scan_json(buf, 2048);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "escaneo: %s", esp_err_to_name(err));
        strcpy(buf, "[]");
    }
    httpd_resp_set_type(req, "application/json");
    esp_err_t r = httpd_resp_sendstr(req, buf);
    free(buf);
    return r;
}

/* Extrae y decodifica un campo del formulario. Ausente = "". false si es inválido. */
static bool form_field(const char *body, const char *key, char *out, size_t size)
{
    esp_err_t err = httpd_query_key_value(body, key, out, size);
    if (err == ESP_ERR_NOT_FOUND) {
        out[0] = '\0';
        return true;
    }
    return err == ESP_OK && proto_url_decode(out);
}

static esp_err_t save_post(httpd_req_t *req)
{
    if (req->content_len == 0 || req->content_len > BODY_MAX) {
        return send_error(req, "Formulario vacío o demasiado grande");
    }
    char body[BODY_MAX + 1];
    size_t got = 0;
    while (got < req->content_len) {
        int r = httpd_req_recv(req, body + got, req->content_len - got);
        if (r == HTTPD_SOCK_ERR_TIMEOUT) {
            continue;
        }
        if (r <= 0) {
            return ESP_FAIL;
        }
        got += (size_t)r;
    }
    body[got] = '\0';

    /* Los búferes llevan margen para el texto codificado (%XX ocupa 3 bytes por carácter). */
    char ssid[100], pass[200], name[100], broker[100];
    if (!form_field(body, "ssid", ssid, sizeof(ssid)) || !form_field(body, "pass", pass, sizeof(pass)) ||
        !form_field(body, "name", name, sizeof(name)) || !form_field(body, "broker", broker, sizeof(broker))) {
        return send_error(req, "Formulario mal formado");
    }
    size_t ssid_len = strlen(ssid), pass_len = strlen(pass);
    if (ssid_len == 0 || ssid_len > 32) {
        return send_error(req, "El nombre de la red debe tener entre 1 y 32 caracteres");
    }
    if (pass_len != 0 && (pass_len < 8 || pass_len > 63)) {
        return send_error(req, "La contraseña WiFi debe tener entre 8 y 63 caracteres (o ninguno si la red es abierta)");
    }
    if (name[0] && !proto_name_valid(name)) {
        return send_error(req, "El nombre del interruptor debe tener entre 1 y 31 caracteres");
    }
    if (!proto_broker_uri_valid(broker)) {
        return send_error(req, "Broker inválido: usa mqtt://host o mqtt://host:puerto");
    }

    esp_err_t err = settings_save_wifi(ssid, pass, name[0] ? name : NULL, broker);
    memset(pass, 0, sizeof(pass));
    memset(body, 0, sizeof(body));
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "no se pudo guardar: %s", esp_err_to_name(err));
        return httpd_resp_send_500(req);
    }
    ESP_LOGI(TAG, "credenciales guardadas para \"%s\"", ssid);
    httpd_resp_set_type(req, "text/html; charset=utf-8");
    httpd_resp_send(req, SAVED, sizeof(SAVED) - 1);
    wifi_mgr_credentials_changed();
    return ESP_OK;
}

void prov_portal_start(void)
{
    if (s_server) {
        return;
    }
    httpd_config_t cfg = HTTPD_DEFAULT_CONFIG();
    cfg.max_open_sockets = 3;
    cfg.lru_purge_enable = true;
    cfg.stack_size = 6144;
    if (httpd_start(&s_server, &cfg) != ESP_OK) {
        ESP_LOGE(TAG, "no se pudo arrancar el servidor");
        s_server = NULL;
        return;
    }
    const httpd_uri_t uris[] = {
        {.uri = "/", .method = HTTP_GET, .handler = page_get},
        {.uri = "/info", .method = HTTP_GET, .handler = info_get},
        {.uri = "/scan", .method = HTTP_GET, .handler = scan_get},
        {.uri = "/save", .method = HTTP_POST, .handler = save_post},
    };
    for (size_t i = 0; i < sizeof(uris) / sizeof(uris[0]); i++) {
        httpd_register_uri_handler(s_server, &uris[i]);
    }
    ESP_LOGI(TAG, "página de configuración en http://192.168.4.1/");
}

void prov_portal_stop(void)
{
    if (s_server) {
        httpd_stop(s_server);
        s_server = NULL;
    }
}
