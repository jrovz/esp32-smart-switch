#pragma once

#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"

/* Eventos que recibe la tarea de control. Las entradas físicas y, más adelante,
 * la interfaz de red publican aquí; solo la tarea de control toca el relé. */
typedef enum {
    APP_EV_TOGGLE_S1,     /* el interruptor de pared pide alternar */
    APP_EV_TOGGLE_BUTTON, /* toque corto en la tapa */
    APP_EV_WAKE_SCREEN,   /* toque largo en la tapa */
    APP_EV_SET_ON,        /* reservado para la interfaz remota */
    APP_EV_SET_OFF,
} app_event_t;

extern QueueHandle_t g_app_events;
