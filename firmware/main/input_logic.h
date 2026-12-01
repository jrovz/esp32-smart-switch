/*
 * Lógica pura de las entradas (sin dependencias de ESP-IDF), para poder
 * probarla en el PC: ver test/host/.
 */
#pragma once

#include <stdbool.h>
#include <stdint.h>

/* ---------------------------------------------------------------- antirrebote */

typedef struct {
    bool stable;          /* estado aceptado */
    bool candidate;       /* última lectura distinta del estado aceptado */
    uint32_t since_ms;    /* desde cuándo se ve el candidato */
    uint32_t debounce_ms; /* tiempo que debe mantenerse para aceptarlo */
} debounce_t;

/* Inicia el filtro con el estado leído al arrancar: así S1 no alterna la luz en el arranque. */
void debounce_init(debounce_t *d, bool initial, uint32_t debounce_ms, uint32_t now_ms);

/* Devuelve true cuando el estado aceptado cambia. */
bool debounce_update(debounce_t *d, bool raw, uint32_t now_ms);

/* ---------------------------------------------------------------- interruptor S1 */

typedef enum {
    S1_MODE_TOGGLE, /* palanca: cada cambio alterna */
    S1_MODE_PUSH,   /* pulsador: solo la pulsación alterna */
} s1_mode_t;

/* ¿Debe alternar la carga este cambio de S1? `active` es el nuevo estado (true = cerrado). */
bool s1_should_toggle(s1_mode_t mode, bool active);

/* ---------------------------------------------------------------- botón de la tapa */

typedef enum {
    CLICK_NONE,
    CLICK_SHORT, /* al soltar, si duró menos que long_ms */
    CLICK_LONG,  /* en cuanto se cumple long_ms, sin esperar a soltar */
} click_event_t;

typedef struct {
    bool pressed;
    bool long_fired;
    uint32_t press_ms;
    uint32_t long_ms;
} click_t;

void click_init(click_t *c, uint32_t long_ms);

/* Llamar en cada muestreo con el estado ya filtrado del botón. */
click_event_t click_update(click_t *c, bool pressed, uint32_t now_ms);
