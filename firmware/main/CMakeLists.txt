idf_component_register(
    SRCS "app_main.c" "relay.c" "inputs.c" "input_logic.c" "state_store.c" "ui.c"
         "proto.c" "settings.c" "wifi_mgr.c" "prov_portal.c" "mqtt_link.c"
    INCLUDE_DIRS "."
    REQUIRES esp_app_format esp_driver_gpio esp_driver_i2c esp_event esp_http_server esp_lcd
             esp_netif esp_timer esp_wifi nvs_flash
)
