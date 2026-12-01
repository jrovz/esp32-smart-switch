#pragma once

#include <stdbool.h>

/* Configura GPIO2 en bajo antes de habilitarlo como salida. Debe ser lo primero en app_main. */
void relay_init_safe(void);

void relay_set(bool on);
bool relay_get(void);

/* LEDs: el de la tapa refleja el relé; el de la placa late como señal de vida. */
void leds_init(void);
void leds_heartbeat(void);
