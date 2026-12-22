#!/usr/bin/env bash
# Install an ARM translation layer into Waydroid (required: UNO! is arm64-only
# and this Waydroid image is x86_64 without a native bridge).
#
# Usage (from the project root):
#   sudo bash tools/install_arm_translation.sh libhoudini   # Intel CPU pick
#   sudo bash tools/install_arm_translation.sh libndk       # fallback
#
# This drives third_party/waydroid_script (casualsnek/waydroid_script), which
# copies the proprietary translation binaries into /var/lib/waydroid/overlay,
# sets the native-bridge properties in /var/lib/waydroid/waydroid.cfg, and
# restarts the container. Only install ONE layer at a time.
set -euo pipefail

LAYER="${1:-libhoudini}"
case "$LAYER" in
  libhoudini|libndk) ;;
  *) echo "usage: sudo bash $0 {libhoudini|libndk}" >&2; exit 2 ;;
esac

if [ "$(id -u)" -ne 0 ]; then
  echo "This step needs root: sudo bash $0 $LAYER" >&2
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
WDS="$PROJECT_DIR/third_party/waydroid_script"
TARGET_USER="${SUDO_USER:-$(stat -c '%U' "$PROJECT_DIR")}"

if [ ! -f "$WDS/main.py" ]; then
  echo "Missing $WDS (clone casualsnek/waydroid_script there first)" >&2
  exit 1
fi

cd "$WDS"

# Build the venv as the desktop user so no root-owned files land in the home.
if [ ! -x venv/bin/python3 ]; then
  runuser -u "$TARGET_USER" -- /usr/bin/python3 -m venv "$WDS/venv"
fi
runuser -u "$TARGET_USER" -- "$WDS/venv/bin/pip" install -q -r "$WDS/requirements.txt"

# waydroid_script shells out to `waydroid`; make sure the system-python CLI
# (with python3-dbus) is used, not a conda python ahead of it in PATH.
export PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
export SUDO_USER="$TARGET_USER"

# Android 13 image, overlayfs mode; installs to /var/lib/waydroid/overlay and
# runs `waydroid upgrade -o` (restarts the container with the new properties).
venv/bin/python3 main.py -a 13 install "$LAYER"

echo
echo "Done. Verify after the container is back:"
echo "  tools/platform-tools/adb -s 192.168.240.112:5555 shell getprop ro.dalvik.vm.native.bridge"
echo "To remove this layer again:"
echo "  sudo $WDS/venv/bin/python3 $WDS/main.py -a 13 remove $LAYER"
