# XGC Scene Generation

Create scene documents and point clouds on Ubuntu 20.04 with ROS Noetic.
The tools also include a CPU library for numerical LiDAR queries. Running
a simulator or a live scene adapter is a separate step.

## Generate a scene

With the XGC APT source configured, run

```bash
sudo apt install ros-noetic-xgc-scene-generation
source /opt/ros/noetic/setup.bash
generate=/opt/ros/noetic/lib/xgc2_scene_runtime/scene_generate.py
"$generate" --describe
echo '{"name":"demo","source":"primitive-forest","parameters":{"count":3,"ring_count":1}}' \
  | "$generate" > scene-request.json
```

The command reads one JSON object from stdin and writes one scene
creation request. The `sceneDocument` field contains the serialized
scene. The generator runs without a ROS master.

## Packages

The metapackage installs three components.

- [Scene runtime](runtime/scene_runtime/README.md) validates, generates
  and edits scene documents.
- [Cluttered environment](generators/cluttered_environment/README.md)
  publishes markers and transforms for configured obstacles.
- [Mockamap](generators/mockamap/README.xgc2.md) publishes procedural
  point clouds. The packaged demos start headless.

Install `ros-noetic-xgc-world-lidar` separately for the
[CPU sensing library](sensors/world_lidar/README.md).

## Build and verify

From the repository root, run `.xgc2/scripts/check_package_compliance.sh`.
With Docker and access to the pinned Noetic build image and package
index, run `.xgc2/scripts/build_debs_in_docker.sh` to build all five
packages and check their installation. The output directory is `debs/`.
See [NOTICE](NOTICE) for component licenses and source availability.
