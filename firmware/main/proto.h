/*
 * Lógica pura del protocolo central <-> interruptor (MQTT, JSON).
 * Contrato: https://github.com/jrovz/esp32-estacion-central/blob/main/docs/protocolo.md
 *
 * Sin ESP-IDF (solo cJSON): se prueba en el PC, ver test/host/.
 * Los constructores devuelven la longitud escrita (sin el '\0') o -1 si no cabe.
 */
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define PROTO_ID_LEN     12 /* MAC en hex, minúsculas */
#define PROTO_CID_MAX    16
#define PROTO_TOKEN_LEN  32 /* 128 bits en hex */
#define PROTO_NAME_MAX   31 /* bytes UTF-8 */
#define PROTO_ROOM_MAX   24
#define PROTO_MODEL      "plc-esp32-v2"
#define PROTO_API        1

/* ------------------------------------------------------------------ origen de los cambios */

typedef enum {
    PROTO_SRC_BOOT,
    PROTO_SRC_S1,
    PROTO_SRC_BUTTON,
    PROTO_SRC_REMOTE,
    PROTO_SRC_LOCAL_PAGE,
    PROTO_SRC_SCHEDULE,
} proto_source_t;

const char *proto_source_str(proto_source_t src);

/* ------------------------------------------------------------------ órdenes */

typedef enum {
    PROTO_OK = 0,
    PROTO_ERR_INVALID_JSON,
    PROTO_ERR_INVALID_OP,
    PROTO_ERR_INVALID_ARGS,
} proto_err_t;

/* Código de error del protocolo ("invalid_json"...); NULL para PROTO_OK. */
const char *proto_err_str(proto_err_t err);

typedef enum {
    PROTO_OP_SET,
    PROTO_OP_TOGGLE,
    PROTO_OP_IDENTIFY,
    PROTO_OP_REBOOT,
    PROTO_OP_OTA,
    PROTO_OP_UNADOPT,
} proto_op_t;

typedef struct {
    char cid[PROTO_CID_MAX + 1]; /* vacío si no venía o no era válido */
    proto_op_t op;
    bool on;          /* PROTO_OP_SET */
    uint16_t seconds; /* PROTO_OP_IDENTIFY, 1..60 */
} proto_cmd_t;

/* `data` no tiene por qué terminar en '\0'. El cid se rellena aunque falle el resto, para el ack. */
proto_err_t proto_parse_cmd(const char *data, size_t len, proto_cmd_t *out);

/* ------------------------------------------------------------------ alta (adopción) */

typedef enum {
    PROTO_ADOPT_CONFIRM,     /* la central aprobó: esperar la pulsación en la tapa */
    PROTO_ADOPT_CREDENTIALS, /* llega el token: guardarlo y reconectar */
    PROTO_ADOPT_REJECT,
} proto_adopt_op_t;

typedef struct {
    proto_adopt_op_t op;
    char token[PROTO_TOKEN_LEN + 1];
    char name[PROTO_NAME_MAX + 1]; /* vacío si no venía */
    char room[PROTO_ROOM_MAX + 1];
} proto_adopt_reply_t;

proto_err_t proto_parse_adopt_reply(const char *data, size_t len, proto_adopt_reply_t *out);

/* Máquina de estados del alta: la pulsación de la tapa solo confirma dentro de la ventana. */
typedef enum {
    ADOPT_IDLE,
    ADOPT_WAIT_BUTTON,
    ADOPT_CONFIRMED,
} adopt_phase_t;

typedef struct {
    adopt_phase_t phase;
    uint32_t deadline_ms;
    uint32_t window_ms;
} adopt_sm_t;

void adopt_sm_init(adopt_sm_t *sm, uint32_t window_ms);
void adopt_sm_request_confirm(adopt_sm_t *sm, uint32_t now_ms);
/* true si la pulsación confirma el alta (y entonces NO debe alternar la luz). */
bool adopt_sm_button(adopt_sm_t *sm, uint32_t now_ms);
/* true si la ventana caducó (vuelve a ADOPT_IDLE): esperando la pulsación, o ya confirmada
 * pero sin credenciales de la central dentro de otra ventana igual. */
bool adopt_sm_tick(adopt_sm_t *sm, uint32_t now_ms);
bool adopt_sm_waiting(const adopt_sm_t *sm, uint32_t now_ms);

/* ------------------------------------------------------------------ mensajes salientes */

typedef struct {
    const char *id;
    const char *name;
    const char *room;
    const char *fw;
    const char *ip; /* NULL o vacío si aún no hay IP */
} proto_info_t;

typedef struct {
    uint32_t uptime_s;
    int8_t rssi;
    uint32_t heap_free;
    uint32_t reboots;
    const char *reset_reason;
    int64_t ts;
} proto_health_t;

int proto_build_state(char *buf, size_t size, bool on, proto_source_t src, int64_t ts);
int proto_build_status(char *buf, size_t size, bool online);
/* error = NULL para un ack correcto. */
int proto_build_ack(char *buf, size_t size, const char *cid, const char *error);
int proto_build_info(char *buf, size_t size, const proto_info_t *info);
int proto_build_health(char *buf, size_t size, const proto_health_t *h);
int proto_build_adopt_announce(char *buf, size_t size, const char *name, const char *fw);
int proto_build_adopt_confirmed(char *buf, size_t size);

/* "plc/v1/dev/<id>/<suffix>" */
int proto_topic_dev(char *buf, size_t size, const char *id, const char *suffix);
/* "plc/v1/adopt/<id>" o "plc/v1/adopt/<id>/reply" */
int proto_topic_adopt(char *buf, size_t size, const char *id, bool reply);

/* ------------------------------------------------------------------ utilidades */

/* Espera antes del reintento número `attempt` (0, 1, 2...): 1 s, 2 s, 4 s... hasta 60 s,
 * con ±20 % de variación a partir de `rnd` para que no reconecten todos a la vez. */
uint32_t proto_backoff_ms(uint32_t attempt, uint32_t rnd);

bool proto_token_valid(const char *s);
bool proto_name_valid(const char *s);  /* 1..31 bytes, sin caracteres de control */
bool proto_room_valid(const char *s);  /* vacío o 1..24 de [a-z0-9-] */
bool proto_broker_uri_valid(const char *s); /* vacío, o mqtt://host[:puerto] */

/* Decodifica en el sitio un valor application/x-www-form-urlencoded ('+' y %XX).
 * Devuelve false si hay una secuencia % inválida o un byte nulo codificado. */
bool proto_url_decode(char *s);
