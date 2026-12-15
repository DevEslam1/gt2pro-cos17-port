#!/usr/bin/env bash
# Optional Linux fastbootd flasher for the v2 port (Realme GT 2 Pro / ferrarri).
# Flashes the same images the recovery zip uses, without touching bootloader/modem.
set -euo pipefail

ROOT="/run/media/eslam/linux/rom"
FASTBOOT="$ROOT/tools/platform-tools/fastboot"
IMG_DIR="$ROOT/v2/40_out/images"

[ -x "$FASTBOOT" ] || { echo "ERROR: fastboot not found at $FASTBOOT"; exit 1; }
[ -d "$IMG_DIR" ] || { echo "ERROR: images dir not found at $IMG_DIR"; exit 1; }

echo "=== ColorOS 17.0.1.201 v2 port -> Realme GT 2 Pro (fastbootd) ==="
"$FASTBOOT" devices

PROD=$("$FASTBOOT" getvar product 2>&1 | awk -F': ' '/^product:/ {print $2}' | tr -d '\r')
case "$PROD" in
  taro|ferrarri|ferrari|RMX3301|RMX3300|RED8ACL1) echo "target: $PROD" ;;
  *) echo "ERROR: unexpected product '$PROD'"; exit 1 ;;
esac

IS_USERSPACE=$("$FASTBOOT" getvar is-userspace 2>&1 | awk -F': ' '/^is-userspace:/ {print $2}' | tr -d '\r')
if [ "$IS_USERSPACE" != "yes" ]; then
  echo "[1/4] rebooting to fastbootd..."
  "$FASTBOOT" reboot fastboot
  sleep 3
fi

echo "[2/4] vbmeta (verity/verification disabled)..."
for v in vbmeta vbmeta_system vbmeta_vendor; do
  "$FASTBOOT" --disable-verity --disable-verification flash "${v}_a" "$IMG_DIR/${v}.img"
  "$FASTBOOT" --disable-verity --disable-verification flash "${v}_b" "$IMG_DIR/${v}.img"
done

echo "[3/4] boot / dtbo / vendor_boot / recovery ..."
for p in boot dtbo vendor_boot recovery; do
  "$FASTBOOT" flash "${p}_a" "$IMG_DIR/${p}.img"
  "$FASTBOOT" flash "${p}_b" "$IMG_DIR/${p}.img"
done

echo "[4/4] logical partitions -> slot A ..."
LOGICAL="my_bigball my_carrier my_company my_engineering my_heytap my_manifest my_preload my_product my_region my_stock odm odm_dlkm product system system_ext vendor vendor_dlkm"
for p in $LOGICAL; do
  "$FASTBOOT" delete-logical-partition "${p}_a-cow" 2>/dev/null || true
  "$FASTBOOT" delete-logical-partition "${p}_b-cow" 2>/dev/null || true
  "$FASTBOOT" delete-logical-partition "${p}_b" 2>/dev/null || true
  "$FASTBOOT" create-logical-partition "${p}_a" 0 2>/dev/null || true
  echo "  flashing ${p}_a"
  "$FASTBOOT" flash "${p}_a" "$IMG_DIR/${p}.img"
done

"$FASTBOOT" set_active a
echo "done. First install: '$FASTBOOT -w' (Format Data), then '$FASTBOOT reboot'."
