#include <cassert>
#include <limits>
#include <stdexcept>
#include <string>
#include <xgc2_world_lidar/sensor_metadata.hpp>
using namespace xgc2_world_lidar;
int main() {
    SensorMetadata m;
    m.backend = "cpu";
    m.observation_model = "crop_through";
    m.prevoxel_leaf_m = {{0.1f, 0.1f, 0.1f}};
    m.range_m = 5.0;
    m.publish_rate_hz = 12.0;
    m.frame_id = "world";
    m.stamp_policy = "pose";
    validateSensorMetadata(m);

    // Explicit GPU requests must fail closed on both validators.
    auto gpu = m;
    gpu.backend = "gpu";
    gpu.observation_model = "lidar_scan";
    bool rejected = false;
    try {
        validateSensorMetadata(gpu);
    } catch (const std::invalid_argument& err) {
        rejected = std::string(err.what()).find("GPU backend is unavailable") != std::string::npos;
    }
    assert(rejected);

    rejected = false;
    try {
        validateGpuSensorMetadata(gpu);
    } catch (const std::invalid_argument& err) {
        rejected = std::string(err.what()).find("GPU backend is unavailable") != std::string::npos;
    }
    assert(rejected);

    // Invalid CPU domain values must continue to throw.
    for (int test = 0; test < 8; ++test) {
        auto bad = m;
        if (test == 0)
            bad.observation_model = "lidar_scan";
        if (test == 1)
            bad.range_m = 0.0;
        if (test == 2)
            bad.publish_rate_hz = std::numeric_limits<double>::quiet_NaN();
        if (test == 3)
            bad.prevoxel_leaf_m[0] = 0.0f;
        if (test == 4)
            bad.frame_id.clear();
        if (test == 5)
            bad.stamp_policy = "wall";
        if (test == 6)
            bad.heading_cos_min = 1.5;
        if (test == 7)
            bad.vertical_slab_tan = -0.1;
        bool failed = false;
        try {
            validateSensorMetadata(bad);
        } catch (const std::invalid_argument&) {
            failed = true;
        }
        assert(failed);
    }
    return 0;
}
