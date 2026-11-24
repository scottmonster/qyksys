#!/usr/bin/env bash
# Run from the Arch ISO:  ./install.sh [options] /dev/DISK
#
# Builds the final archinstall config from config.json:
#   - disk layout: 4 GiB FAT32 ESP at /boot + Btrfs (zstd) with
#     @, @home, @log, @pkg; optional LUKS2 on the Btrfs partition
#   - Snapper as archinstall's snapshot backend
#   - post-install.sh embedded as a custom command (runs in the new system)
# then launches archinstall. Without --silent you get archinstall's menu
# pre-filled, to set users/passwords and review everything before installing.
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
encrypt=1
esp_gib=4
silent=0
dry_run=0

usage() {
  cat <<EOF
Usage: $0 [--no-encrypt] [--esp-size GIB] [--silent] [--dry-run] /dev/DISK
  --no-encrypt   no LUKS on the root partition
  --esp-size N   ESP size in GiB (default 4; limine-snapper-sync recommends >= 4)
  --silent       skip archinstall's menu (needs users in a creds file; see README)
  --dry-run      let archinstall parse/validate the config and stop before
                 touching any disk (safe on a running system)
EOF
  exit 1
}

disk=""
while (($#)); do
  case $1 in
    --no-encrypt) encrypt=0 ;;
    --esp-size) esp_gib=${2:?}; shift ;;
    --silent) silent=1 ;;
    --dry-run) dry_run=1 ;;
    -h|--help) usage ;;
    /dev/*) disk=$1 ;;
    *) usage ;;
  esac
  shift
done
[[ -n $disk ]] || usage
[[ $EUID -eq 0 ]] || { echo "run as root (from the Arch ISO)"; exit 1; }
command -v archinstall >/dev/null || { echo "archinstall not found"; exit 1; }
[[ -b $disk && $(lsblk -dno TYPE "$disk") == disk ]] || { echo "$disk is not a whole disk"; exit 1; }
[[ -d /sys/firmware/efi ]] || { echo "not booted in UEFI mode; this layout needs UEFI"; exit 1; }

if ((!dry_run)); then
  echo
  lsblk -o NAME,SIZE,TYPE,FSTYPE,LABEL,MOUNTPOINTS "$disk"
  echo
  echo "EVERYTHING on $disk will be erased."
  read -rp "Type the disk path again to confirm: " confirm
  [[ $confirm == "$disk" ]] || { echo "aborted"; exit 1; }
fi

work=$(mktemp -d)
chmod 700 "$work"
trap 'rm -rf "$work"' EXIT

creds_args=()
if ((encrypt && dry_run)); then
  echo '{"encryption_password": "dry-run-placeholder"}' >"$work/creds.json"
  creds_args=(--creds "$work/creds.json")
elif ((encrypt)); then
  while true; do
    read -rsp "LUKS passphrase: " p1; echo
    read -rsp "Repeat passphrase: " p2; echo
    [[ -n $p1 && $p1 == "$p2" ]] && break
    echo "empty or mismatched, try again"
  done
  P="$p1" python3 -c 'import json,os,sys; json.dump({"encryption_password": os.environ["P"]}, sys.stdout)' >"$work/creds.json"
  unset p1 p2
  creds_args=(--creds "$work/creds.json")
fi

name=$(basename "$(readlink -f "$disk")")
DISK="$disk" \
DISK_BYTES=$(lsblk -bdno SIZE "$disk") \
SECTOR=$(cat "/sys/block/$name/queue/logical_block_size") \
ESP_GIB="$esp_gib" ENCRYPT="$encrypt" \
python3 - "$here/config.json" "$here/post-install.sh" >"$work/config.json" <<'PY'
import base64, json, os, sys, uuid

cfg = json.load(open(sys.argv[1]))
script = open(sys.argv[2], "rb").read()

sector = int(os.environ["SECTOR"])
mib = 1024 * 1024
total_mib = int(os.environ["DISK_BYTES"]) // mib
esp_mib = int(os.environ["ESP_GIB"]) * 1024
start_root = 1 + esp_mib
root_mib = total_mib - start_root - 1  # leave 1 MiB for the backup GPT
if root_mib < 20 * 1024:
    sys.exit("disk too small (need ~25 GiB)")

def size(v, unit="MiB"):
    return {"value": v, "unit": unit, "sector_size": {"value": sector, "unit": "B"}}

esp_id, root_id = str(uuid.uuid4()), str(uuid.uuid4())
cfg["disk_config"] = {
    "config_type": "default_layout",
    "device_modifications": [{
        "device": os.environ["DISK"],
        "wipe": True,
        "partitions": [
            {
                "obj_id": esp_id, "status": "create", "type": "primary",
                "start": size(1), "size": size(esp_mib),
                "fs_type": "fat32", "mountpoint": "/boot",
                "mount_options": [], "flags": ["boot", "esp"],
                "btrfs": [], "dev_path": None,
            },
            {
                "obj_id": root_id, "status": "create", "type": "primary",
                "start": size(start_root), "size": size(root_mib),
                "fs_type": "btrfs", "mountpoint": None,
                "mount_options": ["compress=zstd"], "flags": [],
                # No @.snapshots: snapper creates /.snapshots nested in @,
                # the layout Omarchy and limine-snapper-sync default to.
                # @log and @pkg stay out of root snapshots/rollbacks.
                "btrfs": [
                    {"name": "@", "mountpoint": "/"},
                    {"name": "@home", "mountpoint": "/home"},
                    {"name": "@log", "mountpoint": "/var/log"},
                    {"name": "@pkg", "mountpoint": "/var/cache/pacman/pkg"},
                ],
                "dev_path": None,
            },
        ],
    }],
    "btrfs_options": {"snapshot_config": {"type": "Snapper"}},
}
if os.environ["ENCRYPT"] == "1":
    cfg["disk_config"]["disk_encryption"] = {
        "encryption_type": "luks",
        "partitions": [root_id],
        "lvm_volumes": [],
    }

b64 = base64.b64encode(script).decode()
cfg["custom_commands"] = [
    f"echo {b64} | base64 -d > /root/qyksys-post-install.sh && bash /root/qyksys-post-install.sh"
]
json.dump(cfg, sys.stdout, indent=4)
PY

# Keep a copy of the generated config (minus secrets) for reference.
cp "$work/config.json" "$here/last-generated-config.json"

args=(--config "$work/config.json" "${creds_args[@]}")
((silent)) && args+=(--silent)
if ((dry_run)); then
  archinstall "${args[@]}" --dry-run
  echo
  echo "Dry run finished (nothing was written to disk). Any config errors are shown above."
  echo "Generated config: $here/last-generated-config.json"
  exit 0
fi

echo
echo "Starting archinstall. In the menu: set root password / user account,"
echo "check disk + encryption, then Install."
archinstall "${args[@]}"

echo
echo "archinstall finished. Before rebooting, check the post-install log:"
echo "  arch-chroot /mnt cat /var/log/qyksys-post-install.log   (if /mnt is still mounted)"
echo "It ends with '==> Done' on success. If it failed, boot the system normally"
echo "(archinstall's own Limine entry is restored) and run: sudo bash /root/qyksys-post-install.sh"
