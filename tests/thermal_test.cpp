// SPDX-License-Identifier: Apache-2.0
// Host substitute for the AIDL types and sensor I/O on RMX2061.
#include <algorithm>
#include <cassert>
#include <iostream>
#include <mutex>
#include <set>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>

enum class TemperatureType { CPU, GPU, BATTERY, SKIN, BCL_CURRENT, BCL_VOLTAGE, BCL_PERCENTAGE, NPU };
enum class ThrottlingSeverity { SEVERE, LIGHT };
#include "config.inc"

static std::vector<target_therm_cfg> config(int soc_id) {
    std::vector<target_therm_cfg> thermalConfig;
    bool bcl_defined = false;
    int limitp = 0;
    std::string hw_platform = "IDP";
    auto it = msm_soc_map.find(soc_id);
    assert(it != msm_soc_map.end());
    std::vector<target_therm_cfg>::iterator it_vec;
    std::unordered_map<int, bool>::const_iterator it_2;
#include "select.inc"
    return thermalConfig;
}

using Temperature = std::string;
struct therm_sensor { Temperature t; };
struct ThermalUtils {
    std::unordered_map<std::string, therm_sensor> thermalConfig;
    std::mutex sens_cb_mutex;
    struct {
        int read_temperature(const therm_sensor& s) { return s.t == "soc" ? -1 : 1; }
    } cmnInst;
    void Notify(therm_sensor&) {}
    int readTemperatures(std::vector<Temperature>&);
};
#include "read.inc"

int main() {
    const std::set<std::string> working = {
        "cpu-0-0-usr", "cpu-0-1-usr", "cpu-0-2-usr", "cpu-0-3-usr", "cpu-0-4-usr",
        "cpu-0-5-usr", "cpu-1-0-usr", "cpu-1-2-usr", "gpuss-0-usr", "xo-therm-usr", "battery"};
    for (int id : {407, 443, 400}) {
        ThermalUtils utils;
        std::set<TemperatureType> types;
        for (const auto& cfg : config(id)) {
            types.insert(cfg.type);
            for (const auto& name : cfg.sensor_list) {
                if (working.count(name) || name == "soc") utils.thermalConfig[name] = {name};
            }
        }
        assert(types.count(TemperatureType::BCL_CURRENT) == (id != 443));
        assert(types.count(TemperatureType::BCL_VOLTAGE) == (id != 443));
        assert(types.count(TemperatureType::BCL_PERCENTAGE) == (id == 400));
        std::vector<Temperature> values;
        int rc = utils.readTemperatures(values);
        if (id == 400) assert(rc < 0 && values.empty()); // unchanged config and error handling
        else assert(rc == 11 && std::set<std::string>(values.begin(), values.end()) == working);
    }
    std::cout << "Thermal: 11 readings on 407 and 443, unaffected 400 control\n";
}
