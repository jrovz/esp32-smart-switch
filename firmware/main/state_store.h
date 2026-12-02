#pragma once

#include <stdbool.h>
#include <stdint.h>

/* Inicia NVS. Si la partición está corrupta o es de otra versión, la borra. */
void state_store_init(void);

/* Último estado guardado del relé; `fallback` si no hay ninguno. */
bool state_store_load_relay(bool fallback);

/* Guarda el estado del relé en flash. Llamarlo con retardo para no desgastarla. */
void state_store_save_relay(bool on);

/* Suma un arranque al contador persistente (llamar una vez al iniciar) y lo devuelve. */
uint32_t state_store_bump_reboots(void);
/* Número de arranques registrados desde la última vez que se borró NVS. */
uint32_t state_store_reboots(void);
