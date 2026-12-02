#include "input_logic.h"

void debounce_init(debounce_t *d, bool initial, uint32_t debounce_ms, uint32_t now_ms)
{
    d->stable = initial;
    d->candidate = initial;
    d->since_ms = now_ms;
    d->debounce_ms = debounce_ms;
}

bool debounce_update(debounce_t *d, bool raw, uint32_t now_ms)
{
    if (raw == d->stable) {
        d->candidate = raw; /* rebote que volvió al estado aceptado: se descarta */
        return false;
    }
    if (raw != d->candidate) {
        d->candidate = raw;
        d->since_ms = now_ms;
        return false;
    }
    /* La resta en uint32_t sigue siendo correcta cuando el contador de ms da la vuelta. */
    if ((uint32_t)(now_ms - d->since_ms) >= d->debounce_ms) {
        d->stable = raw;
        return true;
    }
    return false;
}

bool s1_should_toggle(s1_mode_t mode, bool active)
{
    return mode == S1_MODE_TOGGLE ? true : active;
}

void click_init(click_t *c, uint32_t long_ms, uint32_t setup_ms)
{
    c->pressed = false;
    c->long_fired = false;
    c->setup_fired = false;
    c->press_ms = 0;
    c->long_ms = long_ms;
    c->setup_ms = setup_ms;
}

click_event_t click_update(click_t *c, bool pressed, uint32_t now_ms)
{
    if (pressed && !c->pressed) {
        c->pressed = true;
        c->long_fired = false;
        c->setup_fired = false;
        c->press_ms = now_ms;
        return CLICK_NONE;
    }
    if (pressed && c->pressed) {
        uint32_t held = now_ms - c->press_ms;
        if (!c->long_fired && held >= c->long_ms) {
            c->long_fired = true;
            return CLICK_LONG;
        }
        if (c->long_fired && !c->setup_fired && c->setup_ms > c->long_ms && held >= c->setup_ms) {
            c->setup_fired = true;
            return CLICK_SETUP;
        }
        return CLICK_NONE;
    }
    if (!pressed && c->pressed) {
        c->pressed = false;
        return c->long_fired ? CLICK_NONE : CLICK_SHORT;
    }
    return CLICK_NONE;
}
