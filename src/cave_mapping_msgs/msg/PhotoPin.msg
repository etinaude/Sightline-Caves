# A photo taken at a point of interest, pinned to where the rig was.
# `pose` is the live SLAM estimate. The offline rebuild re-resolves the pose from `stamp`
# against the optimised trajectory, so `stamp` is the authoritative key.

string pin_id
string session_id
builtin_interfaces/Time stamp   # when the kept frame was exposed
string image_path               # relative to the session directory
geometry_msgs/PoseStamped pose  # camera_link in the map frame (live estimate)
