idf_component_register(
    SRCS "app_main.c" "relay.c" "inputs.c" "input_logic.c" "state_store.c" "ui.c"
    INCLUDE_DIRS "."
    REQUIRES esp_driver_gpio esp_driver_i2c esp_lcd esp_timer nvs_flash
)
