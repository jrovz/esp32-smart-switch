/*
 * Asignación de pines de PLC_ESP32 V2 (rev. 4) sobre el ESP32-C6-MINI-1.
 * Única fuente de verdad en el firmware: debe coincidir con
 * docs/especificacion_tecnica.md §6 y con hardware/plc_esp32_v2.kicad_sch.
 *
 * No usar: GPIO4, GPIO5, GPIO8, GPIO9 y GPIO15 (pines de arranque y JTAG),
 * GPIO12/13 (USB D-/D+) ni GPIO24-30 (flash interna del módulo).
 */
#pragma once

#include "driver/gpio.h"

/* Salida del relé K1 a través del MOSFET Q1. Pull-down externo de 100 k (R5). */
#define BOARD_GPIO_RELAY        GPIO_NUM_2

/* Interruptor de pared S1 por el optoacoplador U3. Activo en bajo.
 * Pull-up externo de 47 k (R4) y 1 uF (C5) a GND. */
#define BOARD_GPIO_S1           GPIO_NUM_3

/* LED verde de la placa (LED1 + 1 k). */
#define BOARD_GPIO_LED_STATUS   GPIO_NUM_22

/* Conector J3 hacia la tapa. */
#define BOARD_GPIO_I2C_SDA      GPIO_NUM_6   /* J3.3, pull-up 4k7 (R13) */
#define BOARD_GPIO_I2C_SCL      GPIO_NUM_7   /* J3.4, pull-up 4k7 (R14) */
#define BOARD_GPIO_TAPA_BTN     GPIO_NUM_14  /* J3.5, salida del TTP223 */
#define BOARD_GPIO_TAPA_LED     GPIO_NUM_18  /* J3.6, LED con su resistencia en la tapa */

/* I2C a 100 kHz: con la capacidad del supresor U5 (hasta 100 pF) y 4k7,
 * el tiempo de subida (~490 ns) no cumple el modo rápido (300 ns). */
#define BOARD_I2C_FREQ_HZ       (100 * 1000)
#define BOARD_OLED_I2C_ADDR     0x3C
#define BOARD_OLED_WIDTH        128
#define BOARD_OLED_HEIGHT       64
