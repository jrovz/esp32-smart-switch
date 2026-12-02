/*
 * Enlace con la estación central por MQTT (protocolo plc/v1).
 * Contrato: https://github.com/jrovz/esp32-estacion-central/blob/main/docs/protocolo.md
 *
 * El interruptor abre la conexión: busca la central por mDNS (o usa un broker fijo),
 * se conecta con su token o, sin alta, con el usuario "adopt" para anunciarse.
 * Nunca mueve el relé: las órdenes se publican en la cola de la tarea de control.
 */
#pragma once

#include <stdbool.h>

#include "proto.h"

typedef enum {
    LINK_OFF,         /* sin red */
    LINK_SEARCHING,   /* con red, buscando o conectando a la central */
    LINK_CONNECTED,   /* conectado y dado de alta */
    LINK_ADOPTING,    /* conectado sin alta: anunciándose */
    LINK_WAIT_BUTTON, /* la central aprobó: falta la pulsación en la tapa */
} link_status_t;

/* Antes de wifi_mgr_start(): crea las estructuras que usan los avisos de red. */
void mqtt_link_init(void);
/* Después de wifi_mgr_start(): mDNS y tarea de conexión. */
void mqtt_link_start(void);

void mqtt_link_network_up(void);
void mqtt_link_network_down(void);

/* La tarea de control avisa de cada cambio del relé. No bloquea. */
void mqtt_link_publish_state(bool on, proto_source_t src);

/* Toque corto en la tapa: true si confirmó un alta pendiente (y entonces no debe alternar la luz). */
bool mqtt_link_try_adopt_confirm(void);

link_status_t mqtt_link_status(void);
