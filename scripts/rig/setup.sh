#!/usr/bin/env bash
# On the rig's SBC: run the record button and the status display (rig.py) as the cave-rig
# systemd service, started at boot.
#   scripts/rig/setup.sh            install or update it, and (re)start it
#   scripts/rig/setup.sh --remove   stop and remove it
# Run it as the user who records, after ./install.sh; it asks for sudo. It:
#   - installs libgpiod, and lets the gpio and dialout groups use the GPIO chips and the UART
#   - writes /etc/default/cave-rig, the service's settings, if it isn't there (yours to edit)
#   - makes the lidar's NetworkManager profile connect by itself: a service can't ask for it
#   - stops any login console on the display's UART, which would change its speed
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
user=$(id -un)
unit=/etc/systemd/system/cave-rig.service
conf=/etc/default/cave-rig
rules=/etc/udev/rules.d/60-cave-rig-gpio.rules
con=${LIVOX_NM_CON:-livox-mid360s}

if [ "$(id -u)" -eq 0 ]; then
  echo "Run it as the user who records: it asks for sudo when it needs it." >&2
  exit 1
fi

if [ "${1:-}" = --remove ]; then
  sudo systemctl disable --now cave-rig 2>/dev/null || true
  sudo rm -f "$unit" "$rules"
  sudo systemctl daemon-reload
  echo "Removed the service (kept $conf)."
  exit 0
fi

echo "== libgpiod (sudo)"
sudo apt-get install -y python3-libgpiod gpiod

echo "== GPIO and UART access for $user"
sudo groupadd -f gpio
echo 'SUBSYSTEM=="gpio", KERNEL=="gpiochip*", GROUP="gpio", MODE="0660"' | sudo tee "$rules" >/dev/null
sudo udevadm control --reload-rules
sudo udevadm trigger --subsystem-match=gpio
sudo usermod -aG gpio,dialout "$user"

if [ ! -f "$conf" ]; then
  echo "== Settings -> $conf"
  sudo tee "$conf" >/dev/null <<EOF
# The cave-rig service's settings (scripts/rig/rig.py --help explains them). systemd reads
# this file, so keep comments on lines of their own. After editing: sudo systemctl restart cave-rig
# The button's GPIO line: header pin 7. The button joins it to GND (pin 9).
RIG_BUTTON=GPIO4_A5
# The display's UART: UART8, TX on header pin 11, to the display's RX.
RIG_SERIAL=/dev/ttyS8
# record: raw data (record.sh); slam: build the map as well (slam.sh --record).
RIG_MODE=record
RIG_MAPS=$HOME/cave_maps
# The lidar's IP, to skip looking for it (192.168.1.1XX).
RIG_LIDAR_IP=
# The Ethernet port the lidar is plugged into (ip -br link lists them).
LIVOX_IFACE=${LIVOX_IFACE:-eth0}
EOF
fi
# shellcheck source=/dev/null
. "$conf"

echo "== Lidar network: '$con' connects by itself on $LIVOX_IFACE"
if nmcli -g NAME connection show | grep -qxF "$con"; then
  sudo nmcli connection modify "$con" connection.interface-name "$LIVOX_IFACE" \
    connection.autoconnect yes connection.autoconnect-priority 100
else
  echo "No '$con' profile: run ./install.sh first (scripts/livox/setup.sh makes it)." >&2
fi

tty=$(basename "$RIG_SERIAL")
if [ ! -e "$RIG_SERIAL" ]; then
  echo "Warning: $RIG_SERIAL doesn't exist. Enable that UART in the device tree, or set" >&2
  echo "RIG_SERIAL in $conf to one that does (ls /dev/ttyS*)." >&2
elif systemctl is-enabled --quiet "serial-getty@$tty.service" 2>/dev/null ||
  systemctl is-active --quiet "serial-getty@$tty.service"; then
  echo "== Stopping the login console on $tty"
  sudo systemctl mask --now "serial-getty@$tty.service"
fi

echo "== The cave-rig service"
sudo tee "$unit" >/dev/null <<EOF
[Unit]
Description=Cave rig: record button and status display
After=network.target

[Service]
User=$user
SupplementaryGroups=gpio dialout
EnvironmentFile=$conf
ExecStart=/usr/bin/python3 -u $here/rig.py
Restart=always
RestartSec=3
# On stop it stops the recording as Ctrl-C would and waits for the bag to close (slam saves the
# map first: up to ~150 s). Only then does whatever is left get SIGKILL.
KillMode=mixed
TimeoutStopSec=180

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable cave-rig >/dev/null
sudo systemctl restart cave-rig
sleep 2
systemctl --no-pager --lines 5 status cave-rig || true
cat <<EOF

The button and the display now work whenever the rig is on.
  journalctl -u cave-rig -f     what it's doing (and record.sh's output)
  sudo systemctl stop cave-rig  free the button and UART, e.g. to use the scripts by hand
EOF
