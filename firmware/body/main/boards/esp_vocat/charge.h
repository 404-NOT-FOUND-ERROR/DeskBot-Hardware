#pragma once

#include "battery_state.h"
#include <driver/i2c_master.h>
#include <freertos/FreeRTOS.h>

class Charge {
public:
    Charge(i2c_master_bus_handle_t bus, uint8_t addr);
    bool GetBatteryLevel(int& level, bool& charging, bool& discharging);

private:
    static void TaskFunction(void* context);
    bool ReadWord(uint8_t reg, uint16_t& word);
    bool Identify();
    deskbot_battery::Sample SampleGauge();

    i2c_master_dev_handle_t device_ = nullptr;
    portMUX_TYPE mux_ = portMUX_INITIALIZER_UNLOCKED;
    deskbot_battery::Sample latest_{};
};
