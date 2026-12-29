# Scene runtime

`scene_generate.py --describe` lists source IDs and their parameters.
To generate a scene, supply one JSON object with `name`, `source` and
`parameters` on stdin. Uploaded cloud or tree files use `file` and
`base64` fields. Cloud imports require explicit resolution and
representation. Supported formats include PCD, PLY and binary XYZ.

`SceneStore` preserves authored poses while playing back motion. Obstacle
poses use the scene frame. Part poses are local to the obstacle. Use
metres and XYZW quaternions. Editing, undo, redo, reload and save operate
on the optional working file when supplied. Reload external changes
before editing. A frozen scene rejects edits, undo, redo, reload and save.

Playback starts paused at zero. Reset rewinds playback. Motion models
include hold, constant twist, ping-pong and circles in the XY plane.
`python3 -m xgc2_scene_runtime.assembly` reads one JSON request and
returns a scene document and task without opening a ROS node.
