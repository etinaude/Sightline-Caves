# Rig-wide status, aggregated from SLAM, session, capture, battery and storage.
# The LED policy is derived from this; the web panel shows it in full.

builtin_interfaces/Time stamp

uint8 SLAM_OFF=0
uint8 SLAM_TRACKING=1
uint8 SLAM_DEGRADED=2
uint8 SLAM_LOST=3
uint8 slam_state

bool recording
string session_id

uint8 CAPTURE_IDLE=0
uint8 CAPTURE_BUSY=1
uint8 CAPTURE_OK=2
uint8 CAPTURE_FAILED=3
uint8 capture_state
uint32 pin_count

uint8 BATTERY_UNKNOWN=255
uint8 battery_pct
float32 storage_free_gb

string[] faults  # human-readable; empty when healthy
