# A button interaction reported by the active HAL backend
# (GPIO on the Pi, the web control panel on the laptop).

uint8 BUTTON_CAPTURE=0  # take a photo and pin it to the current pose
uint8 BUTTON_SESSION=1  # start/stop a mapping session (recording)
uint8 BUTTON_POWER=2    # hold to stop the session and shut down cleanly

uint8 EVENT_PRESSED=0
uint8 EVENT_RELEASED=1
uint8 EVENT_HELD=2      # still pressed after the backend's hold threshold

builtin_interfaces/Time stamp
uint8 button
uint8 event
