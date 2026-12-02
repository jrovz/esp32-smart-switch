/*
 * Tests en el PC de main/input_logic.c (sin hardware ni ESP-IDF).
 *   make -C test/host
 */
#include <stdio.h>
#include <stdlib.h>

#include "input_logic.h"

static int s_fail;

#define CHECK(cond)                                                     \
    do {                                                                \
        if (!(cond)) {                                                  \
            printf("  FALLO %s:%d: %s\n", __FILE__, __LINE__, #cond);   \
            s_fail++;                                                   \
        }                                                               \
    } while (0)

/* Alimenta el filtro cada 5 ms (como el firmware) y cuenta los cambios aceptados. */
static int feed(debounce_t *d, bool raw, uint32_t *t, uint32_t dur_ms)
{
    int changes = 0;
    for (uint32_t i = 0; i < dur_ms; i += 5) {
        *t += 5;
        changes += debounce_update(d, raw, *t);
    }
    return changes;
}

static void test_debounce_boot_no_change(void)
{
    debounce_t d;
    uint32_t t = 0;
    debounce_init(&d, true, 50, t);
    CHECK(feed(&d, true, &t, 500) == 0); /* S1 cerrado al arrancar: no alterna */
    CHECK(d.stable == true);
}

static void test_debounce_rejects_bounce(void)
{
    debounce_t d;
    uint32_t t = 0;
    debounce_init(&d, false, 50, t);
    for (int i = 0; i < 6; i++) { /* rebotes de 10 ms */
        CHECK(feed(&d, true, &t, 10) == 0);
        CHECK(feed(&d, false, &t, 10) == 0);
    }
    CHECK(d.stable == false);
}

static void test_debounce_accepts_after_time(void)
{
    debounce_t d;
    uint32_t t = 0;
    debounce_init(&d, false, 50, t);
    CHECK(feed(&d, true, &t, 45) == 0);
    CHECK(feed(&d, true, &t, 15) == 1);
    CHECK(d.stable == true);
    CHECK(feed(&d, true, &t, 200) == 0); /* un solo cambio */
}

static void test_debounce_wraparound(void)
{
    debounce_t d;
    uint32_t t = UINT32_MAX - 20;
    debounce_init(&d, false, 50, t);
    CHECK(feed(&d, true, &t, 100) == 1); /* el contador de ms da la vuelta */
}

static void test_s1_modes(void)
{
    /* Palanca: cerrar y abrir alternan. */
    CHECK(s1_should_toggle(S1_MODE_TOGGLE, true) == true);
    CHECK(s1_should_toggle(S1_MODE_TOGGLE, false) == true);
    /* Pulsador: solo la pulsación alterna, la liberación no (fallo del firmware ESPHome). */
    CHECK(s1_should_toggle(S1_MODE_PUSH, true) == true);
    CHECK(s1_should_toggle(S1_MODE_PUSH, false) == false);
}

static int s_setups;

static click_event_t hold(click_t *c, bool pressed, uint32_t *t, uint32_t dur_ms, int *shorts, int *longs)
{
    click_event_t last = CLICK_NONE;
    for (uint32_t i = 0; i < dur_ms; i += 5) {
        *t += 5;
        click_event_t e = click_update(c, pressed, *t);
        if (e == CLICK_SHORT) (*shorts)++;
        if (e == CLICK_LONG) (*longs)++;
        if (e == CLICK_SETUP) s_setups++;
        if (e != CLICK_NONE) last = e;
    }
    return last;
}

static void test_click_short(void)
{
    click_t c;
    uint32_t t = 0;
    int s = 0, l = 0;
    click_init(&c, 600, 5000);
    hold(&c, true, &t, 200, &s, &l);
    hold(&c, false, &t, 50, &s, &l);
    CHECK(s == 1 && l == 0);
}

static void test_click_long_no_short_on_release(void)
{
    click_t c;
    uint32_t t = 0;
    int s = 0, l = 0;
    click_init(&c, 600, 5000);
    hold(&c, true, &t, 2000, &s, &l); /* el largo se dispara una sola vez mientras se mantiene */
    hold(&c, false, &t, 50, &s, &l);
    CHECK(l == 1 && s == 0);
}

static void test_click_boundary(void)
{
    click_t c;
    uint32_t t = 0;
    int s = 0, l = 0;
    click_init(&c, 600, 5000);
    hold(&c, true, &t, 595, &s, &l);
    hold(&c, false, &t, 5, &s, &l);
    CHECK(s == 1 && l == 0);
}

static void test_click_setup_after_long(void)
{
    click_t c;
    uint32_t t = 0;
    int s = 0, l = 0;
    s_setups = 0;
    click_init(&c, 600, 5000);
    hold(&c, true, &t, 4990, &s, &l);
    CHECK(l == 1 && s_setups == 0); /* a los 4,99 s todavía no */
    hold(&c, true, &t, 3000, &s, &l);
    CHECK(s_setups == 1);           /* una sola vez aunque se siga manteniendo */
    hold(&c, false, &t, 50, &s, &l);
    CHECK(s == 0 && l == 1);        /* soltar no alterna la luz */
}

static void test_click_setup_disabled(void)
{
    click_t c;
    uint32_t t = 0;
    int s = 0, l = 0;
    s_setups = 0;
    click_init(&c, 600, 0);
    hold(&c, true, &t, 10000, &s, &l);
    CHECK(l == 1 && s_setups == 0);
}

static void test_click_setup_rearms(void)
{
    click_t c;
    uint32_t t = 0;
    int s = 0, l = 0;
    s_setups = 0;
    click_init(&c, 600, 5000);
    hold(&c, true, &t, 5100, &s, &l);
    hold(&c, false, &t, 50, &s, &l);
    hold(&c, true, &t, 5100, &s, &l);
    CHECK(s_setups == 2 && l == 2 && s == 0);
}

int main(void)
{
    test_debounce_boot_no_change();
    test_debounce_rejects_bounce();
    test_debounce_accepts_after_time();
    test_debounce_wraparound();
    test_s1_modes();
    test_click_short();
    test_click_long_no_short_on_release();
    test_click_boundary();
    test_click_setup_after_long();
    test_click_setup_disabled();
    test_click_setup_rearms();
    if (s_fail) {
        printf("%d comprobaciones fallaron\n", s_fail);
        return EXIT_FAILURE;
    }
    printf("OK: todas las pruebas de input_logic pasan\n");
    return EXIT_SUCCESS;
}
