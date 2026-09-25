# Desired state of the rig's three status LEDs, published by the health aggregator
# and rendered by whichever HAL backend is running (GPIO pins or web-panel dots).

uint8 OFF=0
uint8 SOLID=1
uint8 BLINK_SLOW=2
uint8 BLINK_FAST=3

uint8 LED_SLAM=0    # tracking quality
uint8 LED_RECORD=1  # recording / capture feedback
uint8 LED_SYSTEM=2  # battery, storage, sensor faults

uint8[3] mode       # indexed by LED_*
