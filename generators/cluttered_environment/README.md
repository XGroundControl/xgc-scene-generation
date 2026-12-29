# Cluttered environment

Run this ROS Noetic generator with an isolated master. It publishes
`visualization_msgs/MarkerArray` on `/cluttered_environment/markers`
and broadcasts obstacle transforms.

```bash
source /opt/ros/noetic/setup.bash
roslaunch cluttered_environment scenario.launch
```

Use `config_file:=/path/to/scenario.yaml` to select another document.
See [the default scene](config/scenario_default.yaml) for primitive
and polytope examples. Pass `obstacle_groups_file` to load reusable
groups. Use `h_polytope_library` or `v_polytope_library` to replace
the bundled template libraries.

MIT license, DMPC Lab contributors. See [LICENSE](LICENSE).
