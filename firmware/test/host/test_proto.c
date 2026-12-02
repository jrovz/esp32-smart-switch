/*
 * Tests en el PC de main/proto.c (protocolo MQTT, sin hardware ni ESP-IDF).
 *   make -C firmware/test/host
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "proto.h"

static int s_fail;

#define CHECK(cond)                                                     \
    do {                                                                \
        if (!(cond)) {                                                  \
            printf("  FALLO %s:%d: %s\n", __FILE__, __LINE__, #cond);   \
            s_fail++;                                                   \
        }                                                               \
    } while (0)

static proto_err_t cmd(const char *json, proto_cmd_t *c)
{
    return proto_parse_cmd(json, strlen(json), c);
}

static void test_cmd_valid(void)
{
    proto_cmd_t c;
    CHECK(cmd("{\"cid\":\"k3f9\",\"op\":\"set\",\"on\":true}", &c) == PROTO_OK);
    CHECK(c.op == PROTO_OP_SET && c.on && strcmp(c.cid, "k3f9") == 0);
    CHECK(cmd("{\"cid\":\"a\",\"op\":\"set\",\"on\":false}", &c) == PROTO_OK && !c.on);
    CHECK(cmd("{\"cid\":\"a\",\"op\":\"toggle\"}", &c) == PROTO_OK && c.op == PROTO_OP_TOGGLE);
    CHECK(cmd("{\"cid\":\"a\",\"op\":\"identify\",\"seconds\":10}", &c) == PROTO_OK && c.seconds == 10);
    CHECK(cmd("{\"cid\":\"a\",\"op\":\"reboot\"}", &c) == PROTO_OK && c.op == PROTO_OP_REBOOT);
    CHECK(cmd("{\"cid\":\"a\",\"op\":\"unadopt\"}", &c) == PROTO_OK && c.op == PROTO_OP_UNADOPT);
    CHECK(cmd("{\"cid\":\"a\",\"op\":\"ota\"}", &c) == PROTO_OK && c.op == PROTO_OP_OTA);
}

static void test_cmd_errors(void)
{
    proto_cmd_t c;
    CHECK(cmd("no es json", &c) == PROTO_ERR_INVALID_JSON);
    CHECK(cmd("[1,2]", &c) == PROTO_ERR_INVALID_JSON);
    CHECK(proto_parse_cmd("", 0, &c) == PROTO_ERR_INVALID_JSON);
    CHECK(proto_parse_cmd(NULL, 5, &c) == PROTO_ERR_INVALID_JSON);

    CHECK(cmd("{\"cid\":\"a1\",\"op\":\"explotar\"}", &c) == PROTO_ERR_INVALID_OP);
    CHECK(strcmp(c.cid, "a1") == 0);                          /* el cid se conserva para el ack */
    CHECK(cmd("{\"cid\":\"a1\"}", &c) == PROTO_ERR_INVALID_OP);
    CHECK(cmd("{\"cid\":\"a1\",\"op\":\"set\"}", &c) == PROTO_ERR_INVALID_ARGS);
    CHECK(cmd("{\"cid\":\"a1\",\"op\":\"set\",\"on\":1}", &c) == PROTO_ERR_INVALID_ARGS);
    CHECK(cmd("{\"cid\":\"a1\",\"op\":\"identify\",\"seconds\":0}", &c) == PROTO_ERR_INVALID_ARGS);
    CHECK(cmd("{\"cid\":\"a1\",\"op\":\"identify\",\"seconds\":61}", &c) == PROTO_ERR_INVALID_ARGS);
    CHECK(cmd("{\"cid\":\"a1\",\"op\":\"identify\",\"seconds\":2.5}", &c) == PROTO_ERR_INVALID_ARGS);

    /* cid obligatorio, de 1 a 16 caracteres [A-Za-z0-9_-] */
    CHECK(cmd("{\"op\":\"toggle\"}", &c) == PROTO_ERR_INVALID_ARGS);
    CHECK(cmd("{\"cid\":\"\",\"op\":\"toggle\"}", &c) == PROTO_ERR_INVALID_ARGS);
    CHECK(cmd("{\"cid\":\"0123456789abcdefX\",\"op\":\"toggle\"}", &c) == PROTO_ERR_INVALID_ARGS);
    CHECK(cmd("{\"cid\":\"a\\\"b\",\"op\":\"toggle\"}", &c) == PROTO_ERR_INVALID_ARGS);
    CHECK(c.cid[0] == '\0');
}

static void test_cmd_not_nul_terminated(void)
{
    /* MQTT entrega el payload sin '\0': solo se leen `len` bytes. */
    const char raw[] = "{\"cid\":\"a\",\"op\":\"toggle\"}BASURA";
    proto_cmd_t c;
    CHECK(proto_parse_cmd(raw, strlen("{\"cid\":\"a\",\"op\":\"toggle\"}"), &c) == PROTO_OK);
    char big[2048];
    memset(big, ' ', sizeof(big));
    CHECK(proto_parse_cmd(big, sizeof(big), &c) == PROTO_ERR_INVALID_JSON); /* demasiado grande */
}

static void test_adopt_reply(void)
{
    proto_adopt_reply_t r;
    const char *ok = "{\"op\":\"credentials\",\"token\":\"0123456789abcdef0123456789abcdef\","
                     "\"name\":\"Sala de estar\",\"room\":\"sala\"}";
    CHECK(proto_parse_adopt_reply(ok, strlen(ok), &r) == PROTO_OK);
    CHECK(r.op == PROTO_ADOPT_CREDENTIALS && strcmp(r.name, "Sala de estar") == 0 && strcmp(r.room, "sala") == 0);
    CHECK(strlen(r.token) == 32);

    const char *bad_token = "{\"op\":\"credentials\",\"token\":\"XYZ\"}";
    CHECK(proto_parse_adopt_reply(bad_token, strlen(bad_token), &r) == PROTO_ERR_INVALID_ARGS);
    CHECK(r.token[0] == '\0');

    const char *bad_room = "{\"op\":\"credentials\",\"token\":\"0123456789abcdef0123456789abcdef\",\"room\":\"Sala!\"}";
    CHECK(proto_parse_adopt_reply(bad_room, strlen(bad_room), &r) == PROTO_ERR_INVALID_ARGS);
    CHECK(r.token[0] == '\0'); /* nunca un token a medias */

    const char *confirm = "{\"op\":\"confirm\"}";
    CHECK(proto_parse_adopt_reply(confirm, strlen(confirm), &r) == PROTO_OK && r.op == PROTO_ADOPT_CONFIRM);
    const char *reject = "{\"op\":\"reject\"}";
    CHECK(proto_parse_adopt_reply(reject, strlen(reject), &r) == PROTO_OK && r.op == PROTO_ADOPT_REJECT);
    const char *other = "{\"op\":\"hola\"}";
    CHECK(proto_parse_adopt_reply(other, strlen(other), &r) == PROTO_ERR_INVALID_OP);
}

static void test_adopt_sm(void)
{
    adopt_sm_t sm;
    adopt_sm_init(&sm, 60000);
    CHECK(!adopt_sm_button(&sm, 100));            /* sin petición, el botón alterna la luz */

    adopt_sm_request_confirm(&sm, 1000);
    CHECK(adopt_sm_waiting(&sm, 30000));
    CHECK(!adopt_sm_tick(&sm, 60999));
    CHECK(adopt_sm_button(&sm, 60999));           /* justo dentro de la ventana */
    CHECK(sm.phase == ADOPT_CONFIRMED);
    CHECK(!adopt_sm_button(&sm, 61000));          /* una segunda pulsación ya alterna */
    CHECK(!adopt_sm_tick(&sm, 120998));           /* confirmada: espera las credenciales... */
    CHECK(adopt_sm_tick(&sm, 120999));            /* ...pero no para siempre */
    CHECK(sm.phase == ADOPT_IDLE);

    adopt_sm_request_confirm(&sm, 0);
    CHECK(adopt_sm_tick(&sm, 60000));             /* caduca */
    CHECK(sm.phase == ADOPT_IDLE);
    CHECK(!adopt_sm_button(&sm, 60001));

    adopt_sm_request_confirm(&sm, UINT32_MAX - 1000); /* el contador de ms da la vuelta */
    CHECK(adopt_sm_waiting(&sm, 5000));
    CHECK(!adopt_sm_waiting(&sm, 60000));
}

static void test_builders(void)
{
    char buf[256];
    CHECK(proto_build_state(buf, sizeof(buf), true, PROTO_SRC_S1, 1764600000) > 0);
    CHECK(strcmp(buf, "{\"relay\":true,\"source\":\"s1\",\"ts\":1764600000}") == 0);
    CHECK(proto_build_status(buf, sizeof(buf), false) > 0 && strcmp(buf, "{\"online\":false}") == 0);
    CHECK(proto_build_ack(buf, sizeof(buf), "k3f9", NULL) > 0 && strcmp(buf, "{\"cid\":\"k3f9\",\"ok\":true}") == 0);
    CHECK(proto_build_ack(buf, sizeof(buf), "a\"b", "invalid_op") > 0);
    CHECK(strcmp(buf, "{\"cid\":\"\",\"ok\":false,\"error\":\"invalid_op\"}") == 0); /* cid malicioso descartado */

    proto_info_t info = {.id = "a1b2c3d4e5f6", .name = "Sala \"principal\"", .room = "sala", .fw = "0.2.0", .ip = "192.168.1.40"};
    CHECK(proto_build_info(buf, sizeof(buf), &info) > 0);
    CHECK(strstr(buf, "\"name\":\"Sala \\\"principal\\\"\"") != NULL); /* comillas escapadas */
    CHECK(strstr(buf, "\"page\":null") != NULL);
    info.ip = NULL;
    CHECK(proto_build_info(buf, sizeof(buf), &info) > 0 && strstr(buf, "\"ip\":null") != NULL);

    proto_health_t h = {.uptime_s = 10, .rssi = -61, .heap_free = 1000, .reboots = 2, .reset_reason = "power_on", .ts = 0};
    CHECK(proto_build_health(buf, sizeof(buf), &h) > 0 && strstr(buf, "\"rssi\":-61") != NULL);

    CHECK(proto_topic_dev(buf, sizeof(buf), "a1b2c3d4e5f6", "state") > 0);
    CHECK(strcmp(buf, "plc/v1/dev/a1b2c3d4e5f6/state") == 0);
    CHECK(proto_topic_adopt(buf, sizeof(buf), "a1b2c3d4e5f6", true) > 0);
    CHECK(strcmp(buf, "plc/v1/adopt/a1b2c3d4e5f6/reply") == 0);

    char tiny[8];
    CHECK(proto_build_state(tiny, sizeof(tiny), true, PROTO_SRC_S1, 0) == -1); /* no cabe */
    CHECK(proto_build_info(tiny, sizeof(tiny), &info) == -1);
}

static void test_backoff(void)
{
    CHECK(proto_backoff_ms(0, 0) == 800);           /* 1 s - 20 % */
    CHECK(proto_backoff_ms(0, 400) == 1200);        /* 1 s + 20 % */
    for (uint32_t a = 0; a < 40; a++) {
        for (uint32_t r = 0; r < 100000; r += 7919) {
            uint32_t v = proto_backoff_ms(a, r);
            CHECK(v >= 800 && v <= 72000);
        }
    }
    CHECK(proto_backoff_ms(100, 0) == 48000);       /* tope de 60 s, -20 % */
    CHECK(proto_backoff_ms(UINT32_MAX, UINT32_MAX) <= 72000);
}

static void test_validators(void)
{
    CHECK(proto_token_valid("0123456789abcdef0123456789abcdef"));
    CHECK(!proto_token_valid("0123456789ABCDEF0123456789abcdef"));
    CHECK(!proto_token_valid("0123456789abcdef0123456789abcde"));
    CHECK(!proto_token_valid("0123456789abcdef0123456789abcdef0"));
    CHECK(!proto_token_valid(NULL));

    CHECK(proto_name_valid("Cocina"));
    CHECK(proto_name_valid("Baño principal")); /* UTF-8 */
    CHECK(!proto_name_valid(""));
    CHECK(!proto_name_valid("linea\nnueva"));
    CHECK(!proto_name_valid("01234567890123456789012345678901")); /* 32 bytes */

    CHECK(proto_room_valid(""));
    CHECK(proto_room_valid("planta-baja"));
    CHECK(!proto_room_valid("Planta"));

    CHECK(proto_broker_uri_valid(""));
    CHECK(proto_broker_uri_valid("mqtt://192.168.1.10:1883"));
    CHECK(proto_broker_uri_valid("mqtt://estacion-central.local"));
    CHECK(!proto_broker_uri_valid("mqtt://"));
    CHECK(!proto_broker_uri_valid("http://x"));
    CHECK(!proto_broker_uri_valid("mqtt://a b"));
    CHECK(!proto_broker_uri_valid("mqtt://user@host"));
}

static void test_url_decode(void)
{
    char a[] = "Mi+Red%20WiFi%C3%B1";
    CHECK(proto_url_decode(a) && strcmp(a, "Mi Red WiFi\xC3\xB1") == 0);
    char b[] = "100%25";
    CHECK(proto_url_decode(b) && strcmp(b, "100%") == 0);
    char c[] = "mal%2";
    CHECK(!proto_url_decode(c));
    char d[] = "mal%zz";
    CHECK(!proto_url_decode(d));
    char e[] = "nulo%00";
    CHECK(!proto_url_decode(e));
    char f[] = "%";
    CHECK(!proto_url_decode(f));
}

int main(void)
{
    test_cmd_valid();
    test_cmd_errors();
    test_cmd_not_nul_terminated();
    test_adopt_reply();
    test_adopt_sm();
    test_builders();
    test_backoff();
    test_validators();
    test_url_decode();
    if (s_fail) {
        printf("%d comprobaciones fallaron\n", s_fail);
        return EXIT_FAILURE;
    }
    printf("OK: todas las pruebas de proto pasan\n");
    return EXIT_SUCCESS;
}
