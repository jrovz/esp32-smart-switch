#pragma once

/*
 * Página de la red de configuración PLC-xxxxxx (http://192.168.4.1/):
 * elegir la WiFi de la casa, poner nombre al interruptor y, opcionalmente, un broker fijo.
 * Solo corre mientras la red de configuración está abierta (lo gestiona wifi_mgr).
 */
void prov_portal_start(void);
void prov_portal_stop(void);
