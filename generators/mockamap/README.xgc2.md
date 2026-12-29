# Mockamap for Noetic

The generator publishes a `sensor_msgs/PointCloud2` map on `/mock_map`.
With a ROS master available, run

```bash
source /opt/ros/noetic/setup.bash
roslaunch mockamap maze2d.launch
```

For visualization, install `ros-noetic-rviz` and add `with_rviz:=true`.
The demo uses the `map` frame. See [NOTICE](NOTICE) for attribution.
