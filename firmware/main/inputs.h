#pragma once

/* Configura S1 y el botón de la tapa y arranca su muestreo cada 5 ms.
 * Publica APP_EV_TOGGLE (S1), APP_EV_BUTTON_SHORT, APP_EV_WAKE_SCREEN y APP_EV_SETUP_MODE. */
void inputs_start(void);
