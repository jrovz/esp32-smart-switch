#pragma once

/* Configura S1 y el botón de la tapa y arranca su muestreo cada 5 ms.
 * Publica APP_EV_TOGGLE_S1, APP_EV_TOGGLE_BUTTON y APP_EV_WAKE_SCREEN en g_app_events. */
void inputs_start(void);
