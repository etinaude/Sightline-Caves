# Sourced by scripts/livox/*.sh: where the Livox software lives and how the lidar is wired.
# Override any LIVOX_* variable from the environment, e.g. LIVOX_IFACE=enx00e04c680001 for a
# USB-Ethernet adapter.

source "$(dirname "${BASH_SOURCE[0]}")/../ros_env.sh"  # system python + ROS 2 Jazzy

LIVOX_HOME="${LIVOX_HOME:-$HOME/livox}"         # SDK, driver workspace, Viewer 2, downloads
LIVOX_IFACE="${LIVOX_IFACE:-eno2}"              # Ethernet port the lidar is plugged into
LIVOX_HOST_IP="${LIVOX_HOST_IP:-192.168.1.50}"  # this computer, as the Mid-360S manual asks
LIVOX_NM_CON="${LIVOX_NM_CON:-livox-mid360s}"   # NetworkManager profile that sets that address
LIVOX_SDK="$LIVOX_HOME/sdk"
LIVOX_WS="$LIVOX_HOME/ws"

# Source the driver workspace built by setup.sh.
livox_source_ws() {
  if [ ! -f "$LIVOX_WS/install/setup.bash" ]; then
    echo "The Livox driver isn't built yet: run scripts/livox/setup.sh first." >&2
    return 1
  fi
  local flags=$-
  set +u  # colcon's setup files aren't -u safe
  source "$LIVOX_WS/install/setup.bash"
  [[ $flags == *u* ]] && set -u
  return 0
}

# Give $LIVOX_IFACE the address $LIVOX_HOST_IP by switching it to the livox profile.
livox_net_up() {
  if ip -4 -o addr show dev "$LIVOX_IFACE" 2>/dev/null | grep -q " $LIVOX_HOST_IP/"; then
    return 0
  fi
  if [ "$(cat "/sys/class/net/$LIVOX_IFACE/carrier" 2>/dev/null)" != 1 ]; then
    echo "No Ethernet link on $LIVOX_IFACE. Check the lidar is powered (9-27 V) and its" >&2
    echo "Ethernet cable is plugged into this port (or set LIVOX_IFACE)." >&2
    return 1
  fi
  echo "Switching $LIVOX_IFACE to the '$LIVOX_NM_CON' profile ($LIVOX_HOST_IP/24)" >&2
  nmcli connection up "$LIVOX_NM_CON" ifname "$LIVOX_IFACE" >/dev/null
}

# Print the IPs of lidars on 192.168.1.100-199, the range the Mid-360S ships in (192.168.1.1XX,
# XX = last two digits of its serial number). A ping fills the ARP table even if the lidar
# doesn't answer ICMP, so the ARP table is what decides. Retries for ~20 s while it boots.
livox_find_lidar() {
  local attempt i found
  for attempt in $(seq 10); do
    for i in $(seq 100 199); do
      ping -c 1 -W 1 -I "$LIVOX_HOST_IP" "192.168.1.$i" >/dev/null 2>&1 &
    done
    wait
    found=$(ip -4 neigh show dev "$LIVOX_IFACE" |
      awk '$1 ~ /^192\.168\.1\.1[0-9][0-9]$/ && /lladdr/ && !/FAILED|INCOMPLETE/ {print $1}' |
      sort -t . -k 4 -n)
    if [ -n "$found" ]; then
      echo "$found"
      return 0
    fi
    echo "No lidar answering on 192.168.1.100-199 yet (attempt $attempt/10)..." >&2
    sleep 1
  done
  return 1
}
