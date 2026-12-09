/*
 * Pasa una forma de onda de SW_IN simulada con ngspice por la lógica REAL del firmware
 * (firmware/main/input_logic.c): muestreo cada 5 ms, antirrebote y decisión de alternar.
 *
 * Entrada (stdin): líneas "t v" (segundos, voltios), en orden creciente de t.
 * Uso: s1_firmware <vil> <vih> <debounce_ms> <toggle|push>
 * Salida: una línea por cambio aceptado: "CAMBIO t_ms estado alterna" y al final "TOTAL n_alternancias".
 *
 * Modelo del GPIO: por debajo de VIL lee 0, por encima de VIH lee 1, y entre ambos mantiene la
 * última lectura (la hoja de datos no garantiza el valor en esa zona; se toma el caso más
 * benigno y el script avisa aparte cuando la señal pasa tiempo en ella).
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "input_logic.h"

#define SAMPLE_MS 5

int main(int argc, char **argv)
{
    if (argc != 5) {
        fprintf(stderr, "uso: %s <vil> <vih> <debounce_ms> <toggle|push>\n", argv[0]);
        return 2;
    }
    double vil = atof(argv[1]);
    double vih = atof(argv[2]);
    uint32_t debounce_ms = (uint32_t)atoi(argv[3]);
    s1_mode_t mode = strcmp(argv[4], "push") == 0 ? S1_MODE_PUSH : S1_MODE_TOGGLE;

    double t, v, t_next = 0.0;
    bool level = true; /* pull-up: en reposo, alto */
    bool initialized = false;
    debounce_t db;
    int toggles = 0;

    while (scanf("%lf %lf", &t, &v) == 2) {
        if (v < vil) {
            level = false;
        } else if (v > vih) {
            level = true;
        }
        if (t + 1e-9 < t_next) {
            continue;
        }
        uint32_t now_ms = (uint32_t)(t * 1000.0 + 0.5);
        /* S1 es activo en bajo: el firmware trata "cerrado" = nivel 0. */
        bool closed = !level;
        if (!initialized) {
            debounce_init(&db, closed, debounce_ms, now_ms);
            initialized = true;
        } else if (debounce_update(&db, closed, now_ms)) {
            bool toggle = s1_should_toggle(mode, db.stable);
            toggles += toggle;
            printf("CAMBIO %u %s %s\n", now_ms, db.stable ? "cerrado" : "abierto", toggle ? "alterna" : "-");
        }
        t_next += SAMPLE_MS / 1000.0;
    }
    printf("TOTAL %d\n", toggles);
    return 0;
}
