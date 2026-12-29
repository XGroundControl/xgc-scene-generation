#pragma once
#include <array>
#include <optional>
#include <string>
namespace xgc2_world_lidar {
// Existing sensor's owned caller configuration, not a wire schema preset.
struct SensorMetadata {
    std::string observation_model; // crop_through, pinhole_depth, lidar_scan
    std::string backend;           // cpu-only build; gpu requests are rejected
    std::array<float, 3> prevoxel_leaf_m{{0, 0, 0}};
    double range_m = 0;
    std::optional<double> heading_cos_min;   // absent: no body-dot predicate
    std::optional<double> vertical_slab_tan; // absent: no fixed world-Z slab
    double publish_rate_hz = 0;
    std::string frame_id, stamp_policy; // explicit caller map/world and zero/pose
    std::string input_cloud_topic, pose_topic, output_topic, pose_type;
    // Retained metadata fields for caller provenance; CPU crop does not read them.
    double min_range_m = 0, h_fov_deg = 0, v_fov_deg = 0;
    int h_res = 0, v_res = 0;
    double point_cover_spacing_m = 0;
};
// CPU-only build: validates crop_through/cpu and rejects backend == "gpu".
void validateSensorMetadata(const SensorMetadata& m);
// Always throws std::invalid_argument because GPU sensing is unavailable here.
[[noreturn]] void validateGpuSensorMetadata(const SensorMetadata& m);
} // namespace xgc2_world_lidar
