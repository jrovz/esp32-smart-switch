#pragma once

#include <stdbool.h>
#include <stdint.h>

#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "proto.h"

/*
 * Eventos que recibe la tarea de control. Las entradas físicas, la red y (más adelante)
 * la página local y los horarios publican aquí; solo la tarea de control toca el relé.
 */
typedef enum {
    APP_EV_TOGGLE,       /* alternar el relé (source dice quién lo pide) */
    APP_EV_SET,          /* fijar el relé en `on` */
    APP_EV_BUTTON_SHORT, /* toque corto en la tapa: alterna, o confirma un alta pendiente */
    APP_EV_WAKE_SCREEN,  /* toque largo en la tapa */
    APP_EV_SETUP_MODE,   /* pulsación de 5 s: abre la red de configuración */
    APP_EV_IDENTIFY,     /* parpadear el LED de la tapa `seconds` segundos */
    APP_EV_REBOOT,       /* reinicio controlado: guarda el estado antes */
} app_ev_type_t;

typedef struct {
    app_ev_type_t type;
    proto_source_t source;
    bool on;
    uint16_t seconds;
} app_event_t;

extern QueueHandle_t g_app_events;

/* Publica un evento sin bloquear. Devuelve false si la cola está llena. */
bool app_post(app_event_t ev);
