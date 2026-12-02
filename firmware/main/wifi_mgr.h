/*
 * WiFi del interruptor: conexión a la red de la casa y red de configuración PLC-xxxxxx.
 *
 * Reglas: nunca reinicia el chip por falta de red; reconecta con espera creciente (1–60 s).
 * Todos los cambios de modo pasan por una sola tarea ("wifi") para no pisarse.
 */
#pragma once

#include <stdbool.h>
#include <stddef.h>

#include "esp_err.h"

typedef enum {
    WIFI_ST_OFF,        /* sin credenciales */
    WIFI_ST_CONNECTING,
    WIFI_ST_UP,         /* con IP */
} wifi_status_t;

/* Arranca la radio. Sin credenciales abre la red de configuración (sin límite de tiempo). */
void wifi_mgr_start(void);

/* Abre la red de configuración (pulsación de 5 s). Se cierra sola tras APP_SETUP_AP_TIMEOUT_MIN. */
void wifi_mgr_enter_setup(void);

/* La página de configuración guardó credenciales nuevas: cerrar la red de configuración y conectar. */
void wifi_mgr_credentials_changed(void);

wifi_status_t wifi_mgr_status(void);
bool wifi_mgr_setup_active(void);
const char *wifi_mgr_setup_ssid(void); /* "PLC-d4e5f6" */

/* IP actual en texto ("" sin IP). */
void wifi_mgr_ip(char *buf, size_t size);
/* RSSI del punto de acceso, 0 si no hay conexión. */
int wifi_mgr_rssi(void);

/* Escaneo bloqueante (~2 s) para la página de configuración: JSON [{"ssid","rssi","secure"}]. */
esp_err_t wifi_mgr_scan_json(char *buf, size_t size);
