#pragma once

#include <stdbool.h>

/* Inicia NVS. Si la partición está corrupta o es de otra versión, la borra. */
void state_store_init(void);

/* Último estado guardado del relé; `fallback` si no hay ninguno. */
bool state_store_load_relay(bool fallback);

/* Guarda el estado del relé en flash. Llamarlo con retardo para no desgastarla. */
void state_store_save_relay(bool on);
