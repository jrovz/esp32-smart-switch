/*
 * Identidad del equipo y ajustes de red guardados en NVS (espacio "dev").
 * Las lecturas devuelven una copia protegida por mutex: se pueden llamar desde cualquier tarea.
 *
 * Nota de seguridad: NVS no está cifrada todavía, así que la contraseña WiFi y el token quedan en
 * claro en la flash. El cifrado de flash y NVS queda para el endurecimiento de producción.
 */
#pragma once

#include <stdbool.h>

#include "esp_err.h"
#include "proto.h"

typedef struct {
    char ssid[33];
    char pass[65];
    char name[PROTO_NAME_MAX + 1];
    char room[PROTO_ROOM_MAX + 1];
    char token[PROTO_TOKEN_LEN + 1]; /* vacío = sin alta */
    char broker[96];                 /* vacío = buscar la central por mDNS */
} settings_t;

/* Lee NVS. Llamar después de state_store_init(). */
void settings_init(void);

void settings_get(settings_t *out);
bool settings_has_wifi(void);
bool settings_adopted(void);

/* Desde la red de configuración. name y broker pueden ser NULL para no cambiarlos. */
esp_err_t settings_save_wifi(const char *ssid, const char *pass, const char *name, const char *broker);
/* Desde el alta. name y room vacíos no cambian los actuales. */
esp_err_t settings_save_adoption(const char *token, const char *name, const char *room);
esp_err_t settings_clear_token(void);

/* "a1b2c3d4e5f6" (MAC WiFi STA) y "plc-d4e5f6". */
const char *settings_device_id(void);
const char *settings_hostname(void);
