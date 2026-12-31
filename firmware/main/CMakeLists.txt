# Component "main" of the Tiny TDR firmware. The pure-C modules (cmd_parser, awake_logic,
# pulse_calc) have no ESP-IDF dependency and are also compiled by tests/run_host_tests.ps1.
# No esp_wifi / bt / lwip components are required: the build contains no radio code.
idf_component_register(
    SRCS "app_main.c" "cmd_parser.c" "awake_logic.c" "pulse_calc.c" "genmode.c" "pulse.c" "power.c"
    INCLUDE_DIRS "."
    REQUIRES driver esp_driver_usb_serial_jtag esp_driver_gpio esp_driver_ledc esp_driver_rmt esp_adc esp_timer nvs_flash esp_system esp_hw_support freertos
)
