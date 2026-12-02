#include "proto.h"

#include <inttypes.h>
#include <stdio.h>
#include <string.h>

#include "cJSON.h"

/* ------------------------------------------------------------------ utilidades internas */

static size_t bounded_len(const char *s, size_t max)
{
    size_t n = 0;
    while (n < max && s[n] != '\0') {
        n++;
    }
    return n;
}

static void copy_str(char *dst, size_t dst_size, const char *src)
{
    size_t n = bounded_len(src, dst_size - 1);
    memcpy(dst, src, n);
    dst[n] = '\0';
}

/* Resultado de snprintf -> longitud o -1 si no cupo. */
static int fit(int n, size_t size)
{
    return (n < 0 || (size_t)n >= size) ? -1 : n;
}

/* cJSON_Parse necesita '\0': se trabaja sobre una copia acotada. */
#define PARSE_MAX 1024

static cJSON *parse_bounded(const char *data, size_t len)
{
    if (!data || len == 0 || len > PARSE_MAX) {
        return NULL;
    }
    return cJSON_ParseWithLength(data, len);
}

static int print_json(cJSON *root, char *buf, size_t size)
{
    if (!root || size == 0 || size > INT32_MAX) {
        cJSON_Delete(root);
        return -1;
    }
    /* cJSON_PrintPreallocated pide 5 bytes de margen sobre el resultado. */
    bool ok = cJSON_PrintPreallocated(root, buf, (int)size, false);
    cJSON_Delete(root);
    if (!ok) {
        return -1;
    }
    size_t n = bounded_len(buf, size);
    return n < size ? (int)n : -1;
}

static bool cid_valid(const char *s)
{
    size_t n = bounded_len(s, PROTO_CID_MAX + 1);
    if (n == 0 || n > PROTO_CID_MAX) {
        return false;
    }
    for (size_t i = 0; i < n; i++) {
        char c = s[i];
        bool ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '-' || c == '_';
        if (!ok) {
            return false;
        }
    }
    return true;
}

/* ------------------------------------------------------------------ origen y errores */

const char *proto_source_str(proto_source_t src)
{
    switch (src) {
    case PROTO_SRC_BOOT:       return "boot";
    case PROTO_SRC_S1:         return "s1";
    case PROTO_SRC_BUTTON:     return "button";
    case PROTO_SRC_REMOTE:     return "remote";
    case PROTO_SRC_LOCAL_PAGE: return "local_page";
    case PROTO_SRC_SCHEDULE:   return "schedule";
    }
    return "boot";
}

const char *proto_err_str(proto_err_t err)
{
    switch (err) {
    case PROTO_OK:               return NULL;
    case PROTO_ERR_INVALID_JSON: return "invalid_json";
    case PROTO_ERR_INVALID_OP:   return "invalid_op";
    case PROTO_ERR_INVALID_ARGS: return "invalid_args";
    }
    return "invalid_json";
}

/* ------------------------------------------------------------------ órdenes */

proto_err_t proto_parse_cmd(const char *data, size_t len, proto_cmd_t *out)
{
    memset(out, 0, sizeof(*out));
    cJSON *root = parse_bounded(data, len);
    if (!cJSON_IsObject(root)) {
        cJSON_Delete(root);
        return PROTO_ERR_INVALID_JSON;
    }

    proto_err_t err = PROTO_OK;
    const cJSON *cid = cJSON_GetObjectItemCaseSensitive(root, "cid");
    if (cJSON_IsString(cid) && cid_valid(cid->valuestring)) {
        copy_str(out->cid, sizeof(out->cid), cid->valuestring);
    } else {
        err = PROTO_ERR_INVALID_ARGS; /* el cid es obligatorio */
    }

    const cJSON *op = cJSON_GetObjectItemCaseSensitive(root, "op");
    const char *ops = cJSON_IsString(op) ? op->valuestring : "";
    if (strcmp(ops, "set") == 0) {
        out->op = PROTO_OP_SET;
        const cJSON *on = cJSON_GetObjectItemCaseSensitive(root, "on");
        if (cJSON_IsBool(on)) {
            out->on = cJSON_IsTrue(on);
        } else if (err == PROTO_OK) {
            err = PROTO_ERR_INVALID_ARGS;
        }
    } else if (strcmp(ops, "toggle") == 0) {
        out->op = PROTO_OP_TOGGLE;
    } else if (strcmp(ops, "identify") == 0) {
        out->op = PROTO_OP_IDENTIFY;
        const cJSON *sec = cJSON_GetObjectItemCaseSensitive(root, "seconds");
        if (cJSON_IsNumber(sec) && sec->valuedouble >= 1 && sec->valuedouble <= 60 &&
            sec->valuedouble == (double)(int)sec->valuedouble) {
            out->seconds = (uint16_t)sec->valueint;
        } else if (err == PROTO_OK) {
            err = PROTO_ERR_INVALID_ARGS;
        }
    } else if (strcmp(ops, "reboot") == 0) {
        out->op = PROTO_OP_REBOOT;
    } else if (strcmp(ops, "ota") == 0) {
        out->op = PROTO_OP_OTA;
    } else if (strcmp(ops, "unadopt") == 0) {
        out->op = PROTO_OP_UNADOPT;
    } else {
        err = PROTO_ERR_INVALID_OP; /* manda sobre invalid_args */
    }

    cJSON_Delete(root);
    return err;
}

/* ------------------------------------------------------------------ alta */

proto_err_t proto_parse_adopt_reply(const char *data, size_t len, proto_adopt_reply_t *out)
{
    memset(out, 0, sizeof(*out));
    cJSON *root = parse_bounded(data, len);
    if (!cJSON_IsObject(root)) {
        cJSON_Delete(root);
        return PROTO_ERR_INVALID_JSON;
    }

    proto_err_t err = PROTO_OK;
    const cJSON *op = cJSON_GetObjectItemCaseSensitive(root, "op");
    const char *ops = cJSON_IsString(op) ? op->valuestring : "";
    if (strcmp(ops, "confirm") == 0) {
        out->op = PROTO_ADOPT_CONFIRM;
    } else if (strcmp(ops, "reject") == 0) {
        out->op = PROTO_ADOPT_REJECT;
    } else if (strcmp(ops, "credentials") == 0) {
        out->op = PROTO_ADOPT_CREDENTIALS;
        const cJSON *token = cJSON_GetObjectItemCaseSensitive(root, "token");
        const cJSON *name = cJSON_GetObjectItemCaseSensitive(root, "name");
        const cJSON *room = cJSON_GetObjectItemCaseSensitive(root, "room");
        if (!cJSON_IsString(token) || !proto_token_valid(token->valuestring)) {
            err = PROTO_ERR_INVALID_ARGS;
        } else {
            copy_str(out->token, sizeof(out->token), token->valuestring);
        }
        if (cJSON_IsString(name)) {
            if (proto_name_valid(name->valuestring)) {
                copy_str(out->name, sizeof(out->name), name->valuestring);
            } else {
                err = PROTO_ERR_INVALID_ARGS;
            }
        }
        if (cJSON_IsString(room)) {
            if (proto_room_valid(room->valuestring)) {
                copy_str(out->room, sizeof(out->room), room->valuestring);
            } else {
                err = PROTO_ERR_INVALID_ARGS;
            }
        }
        if (err != PROTO_OK) {
            memset(out->token, 0, sizeof(out->token)); /* nunca dejar un token a medias */
        }
    } else {
        err = PROTO_ERR_INVALID_OP;
    }

    cJSON_Delete(root);
    return err;
}

void adopt_sm_init(adopt_sm_t *sm, uint32_t window_ms)
{
    sm->phase = ADOPT_IDLE;
    sm->deadline_ms = 0;
    sm->window_ms = window_ms;
}

void adopt_sm_request_confirm(adopt_sm_t *sm, uint32_t now_ms)
{
    sm->phase = ADOPT_WAIT_BUTTON;
    sm->deadline_ms = now_ms + sm->window_ms;
}

static bool expired(const adopt_sm_t *sm, uint32_t now_ms)
{
    return (int32_t)(now_ms - sm->deadline_ms) >= 0;
}

bool adopt_sm_waiting(const adopt_sm_t *sm, uint32_t now_ms)
{
    return sm->phase == ADOPT_WAIT_BUTTON && !expired(sm, now_ms);
}

bool adopt_sm_button(adopt_sm_t *sm, uint32_t now_ms)
{
    if (!adopt_sm_waiting(sm, now_ms)) {
        return false;
    }
    sm->phase = ADOPT_CONFIRMED;
    sm->deadline_ms = now_ms + sm->window_ms; /* plazo para que lleguen las credenciales */
    return true;
}

bool adopt_sm_tick(adopt_sm_t *sm, uint32_t now_ms)
{
    if (sm->phase != ADOPT_IDLE && expired(sm, now_ms)) {
        sm->phase = ADOPT_IDLE;
        return true;
    }
    return false;
}

/* ------------------------------------------------------------------ mensajes salientes */

int proto_build_state(char *buf, size_t size, bool on, proto_source_t src, int64_t ts)
{
    return fit(snprintf(buf, size, "{\"relay\":%s,\"source\":\"%s\",\"ts\":%" PRId64 "}",
                        on ? "true" : "false", proto_source_str(src), ts),
               size);
}

int proto_build_status(char *buf, size_t size, bool online)
{
    return fit(snprintf(buf, size, "{\"online\":%s}", online ? "true" : "false"), size);
}

int proto_build_ack(char *buf, size_t size, const char *cid, const char *error)
{
    /* El cid ya viene validado ([A-Za-z0-9_-]); si no, se manda vacío: no hace falta escapar. */
    const char *c = (cid && cid_valid(cid)) ? cid : "";
    if (!error) {
        return fit(snprintf(buf, size, "{\"cid\":\"%s\",\"ok\":true}", c), size);
    }
    return fit(snprintf(buf, size, "{\"cid\":\"%s\",\"ok\":false,\"error\":\"%s\"}", c, error), size);
}

int proto_build_info(char *buf, size_t size, const proto_info_t *info)
{
    cJSON *root = cJSON_CreateObject();
    if (!root) {
        return -1;
    }
    cJSON_AddStringToObject(root, "id", info->id);
    cJSON_AddStringToObject(root, "name", info->name ? info->name : "");
    cJSON_AddStringToObject(root, "room", info->room ? info->room : "");
    cJSON_AddStringToObject(root, "model", PROTO_MODEL);
    cJSON_AddStringToObject(root, "fw", info->fw);
    cJSON_AddNumberToObject(root, "api", PROTO_API);
    if (info->ip && info->ip[0]) {
        cJSON_AddStringToObject(root, "ip", info->ip);
    } else {
        cJSON_AddNullToObject(root, "ip");
    }
    cJSON_AddNullToObject(root, "page"); /* llega con la página local (issue #9) */
    return print_json(root, buf, size);
}

int proto_build_health(char *buf, size_t size, const proto_health_t *h)
{
    return fit(snprintf(buf, size,
                        "{\"uptime_s\":%" PRIu32 ",\"rssi\":%d,\"heap_free\":%" PRIu32 ",\"reboots\":%" PRIu32
                        ",\"reset_reason\":\"%s\",\"parent\":null,\"ts\":%" PRId64 "}",
                        h->uptime_s, h->rssi, h->heap_free, h->reboots,
                        h->reset_reason ? h->reset_reason : "unknown", h->ts),
               size);
}

int proto_build_adopt_announce(char *buf, size_t size, const char *name, const char *fw)
{
    cJSON *root = cJSON_CreateObject();
    if (!root) {
        return -1;
    }
    cJSON_AddStringToObject(root, "model", PROTO_MODEL);
    cJSON_AddStringToObject(root, "fw", fw);
    cJSON_AddStringToObject(root, "name", name ? name : "");
    cJSON_AddNumberToObject(root, "api", PROTO_API);
    return print_json(root, buf, size);
}

int proto_build_adopt_confirmed(char *buf, size_t size)
{
    return fit(snprintf(buf, size, "{\"confirmed\":true}"), size);
}

int proto_topic_dev(char *buf, size_t size, const char *id, const char *suffix)
{
    return fit(snprintf(buf, size, "plc/v1/dev/%s/%s", id, suffix), size);
}

int proto_topic_adopt(char *buf, size_t size, const char *id, bool reply)
{
    return fit(snprintf(buf, size, "plc/v1/adopt/%s%s", id, reply ? "/reply" : ""), size);
}

/* ------------------------------------------------------------------ utilidades */

uint32_t proto_backoff_ms(uint32_t attempt, uint32_t rnd)
{
    const uint32_t max_ms = 60000;
    uint32_t base = attempt >= 6 ? max_ms : (1000u << attempt); /* 1, 2, 4, 8, 16, 32 s */
    if (base > max_ms) {
        base = max_ms;
    }
    uint32_t span = base / 5;                 /* ±20 % */
    return base - span + rnd % (2 * span + 1);
}

bool proto_token_valid(const char *s)
{
    if (!s || bounded_len(s, PROTO_TOKEN_LEN + 1) != PROTO_TOKEN_LEN) {
        return false;
    }
    for (size_t i = 0; i < PROTO_TOKEN_LEN; i++) {
        char c = s[i];
        if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) {
            return false;
        }
    }
    return true;
}

bool proto_name_valid(const char *s)
{
    if (!s) {
        return false;
    }
    size_t n = bounded_len(s, PROTO_NAME_MAX + 1);
    if (n == 0 || n > PROTO_NAME_MAX) {
        return false;
    }
    for (size_t i = 0; i < n; i++) {
        unsigned char c = (unsigned char)s[i];
        if (c < 0x20 || c == 0x7f) {
            return false;
        }
    }
    return true;
}

bool proto_room_valid(const char *s)
{
    if (!s) {
        return false;
    }
    size_t n = bounded_len(s, PROTO_ROOM_MAX + 1);
    if (n > PROTO_ROOM_MAX) {
        return false;
    }
    for (size_t i = 0; i < n; i++) {
        char c = s[i];
        if (!((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '-')) {
            return false;
        }
    }
    return true;
}

bool proto_broker_uri_valid(const char *s)
{
    if (!s) {
        return false;
    }
    size_t n = bounded_len(s, 96);
    if (n == 0) {
        return true;
    }
    if (n >= 96 || strncmp(s, "mqtt://", 7) != 0 || n == 7) {
        return false;
    }
    for (size_t i = 7; i < n; i++) {
        char c = s[i];
        bool ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') ||
                  c == '.' || c == '-' || c == ':';
        if (!ok) {
            return false;
        }
    }
    return true;
}

static int hex_val(char c)
{
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

bool proto_url_decode(char *s)
{
    char *w = s;
    for (const char *r = s; *r; r++) {
        if (*r == '+') {
            *w++ = ' ';
        } else if (*r == '%') {
            int hi = hex_val(r[1]);
            int lo = hi < 0 ? -1 : hex_val(r[2]);
            if (lo < 0) {
                return false;
            }
            char c = (char)(hi * 16 + lo);
            if (c == '\0') {
                return false;
            }
            *w++ = c;
            r += 2;
        } else {
            *w++ = *r;
        }
    }
    *w = '\0';
    return true;
}
