# World LiDAR

The CPU library converts geometry, samples surfaces and queries rays.
The Noetic package provides `libxgc2_world_lidar.a`, headers and
configuration presets. It includes the scan pool and does not launch
a ROS node.

For the standalone geometry target `XgcWorldLidar::Geometry`, use
CMake 3.16+, a C++17 compiler, Eigen and `libxgc-math-scene-dev`.
From this directory, run

```bash
cmake -S library -B build -DXGC_WORLD_LIDAR_METADATA_TEST=ON
cmake --build build --parallel 2
(cd build && ctest --output-on-failure)
```

This standalone target excludes the scan pool. Explicit GPU requests
fail at configuration or metadata validation. No GPU driver is required.
