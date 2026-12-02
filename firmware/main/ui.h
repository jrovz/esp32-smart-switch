#pragma once

#include <stdbool.h>

/* Inicia el bus I2C y la OLED de la tapa. Devuelve false si la pantalla no responde
 * (tapa desconectada o sin OLED): el resto del equipo sigue funcionando igual. */
bool ui_init(void);

/* Actualiza el estado mostrado. Seguro de llamar aunque no haya pantalla. */
void ui_show_relay(bool on);

/* Enciende la pantalla y reinicia el temporizador de apagado. */
void ui_wake(void);

/* Línea superior (estado de red y nombre) e inferior (indicaciones). Copian el texto;
 * solo redibujan si cambia. Seguras de llamar aunque no haya pantalla. */
void ui_set_status(const char *text);
void ui_set_hint(const char *text);
