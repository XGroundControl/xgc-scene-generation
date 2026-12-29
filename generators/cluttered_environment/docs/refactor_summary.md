# Obstacle visualization

Launch `cluttered_environment scenario.launch` with `roslaunch`. Set
`global.world_frame_id` to the fixed frame used in your visualization.
The node publishes obstacle transforms and the marker array on
`/cluttered_environment/markers`. Set `global.publish_rate` and
`global.tf_publish_rate` in hertz.
