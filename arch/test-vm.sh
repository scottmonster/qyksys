#!/usr/bin/env bash
# Test VM for install.sh: a UEFI libvirt VM that boots the Arch ISO.
#
#   ./test-vm.sh reset [ISO]   (re)create the VM from scratch, booting the ISO
#                              (default: newest ~/Downloads/archlinux-*.iso)
#   ./test-vm.sh delete        remove the VM and its disk
#   ./test-vm.sh start         start the VM (after the first reboot it boots
#                              the installed disk, not the ISO)
#   ./test-vm.sh serve         serve this folder over HTTP to the VM and type
#                              "curl -s 192.168.122.1:8000/i | bash" into it
#                              (tests local edits; --no-type to only print it)
#   ./test-vm.sh type 'TEXT'   type TEXT + Enter into the VM's console
#   ./test-vm.sh logs          copy the install logs out of the VM to ./vm-logs/
#   ./test-vm.sh exec 'CMD'    run a shell command inside the VM, print output
#   ./test-vm.sh view          open the VM's screen in virt-manager
#   ./test-vm.sh theme         list the installed VM's boot themes (* = current)
#   ./test-vm.sh theme NAME    make NAME the boot theme (generating/downloading
#                              it if needed) and reboot to show it at the
#                              passphrase prompt
#   ./test-vm.sh theme NAME --preview
#                              show it on the VM's screen now, no reboot
#                              (press Enter in the VM to end it)
#
# logs/exec use the QEMU guest agent, which the Arch ISO runs out of the box
# (post-install.sh also installs it on the new system when it's in a VM).
# Inside the VM the target disk is /dev/vda.
set -euo pipefail

NAME=${VM_NAME:-qyksys-arch-test}
DISK_GB=${DISK_GB:-40}
RAM_MB=${RAM_MB:-8192}
CPUS=${CPUS:-4}
PORT=${PORT:-8000}
POOL=default
CONN=qemu:///system
OVMF=/usr/share/edk2/x64
here=$(cd "$(dirname "$0")" && pwd)
v() { virsh -c "$CONN" "$@"; }

delete_vm() {
  if v dominfo "$NAME" >/dev/null 2>&1; then
    v destroy "$NAME" >/dev/null 2>&1 || true
    v undefine "$NAME" --nvram --remove-all-storage >/dev/null
    echo "Removed VM $NAME"
  fi
  v vol-delete "$NAME.qcow2" --pool "$POOL" >/dev/null 2>&1 || true
}

create_vm() {
  local iso=${1:-$(ls -t "$HOME"/Downloads/archlinux-*-x86_64.iso 2>/dev/null | head -1)}
  [[ -f $iso ]] || { echo "no Arch ISO found (pass its path)"; exit 1; }

  # libvirt's qemu can't read files in a 700 home dir, so copy the ISO into
  # the storage pool (only if that version isn't there yet).
  local iso_vol iso_path
  iso_vol=$(basename "$iso")
  if ! v vol-info "$iso_vol" --pool "$POOL" >/dev/null 2>&1; then
    echo "Uploading $iso_vol to the '$POOL' pool"
    v vol-create-as "$POOL" "$iso_vol" "$(stat -c %s "$iso")" --format raw >/dev/null
    v vol-upload "$iso_vol" "$iso" --pool "$POOL"
  fi
  iso_path=$(v vol-path "$iso_vol" --pool "$POOL")

  delete_vm

  # UEFI without Secure Boot (Limine and the ISO aren't signed).
  virt-install --connect "$CONN" \
    --name "$NAME" \
    --osinfo archlinux \
    --memory "$RAM_MB" --vcpus "$CPUS" --cpu host-passthrough \
    --boot loader="$OVMF/OVMF_CODE.4m.fd",loader.readonly=yes,loader.type=pflash,nvram.template="$OVMF/OVMF_VARS.4m.fd",loader_secure=no \
    --disk pool="$POOL",size="$DISK_GB",format=qcow2,bus=virtio,discard=unmap \
    --cdrom "$iso_path" \
    --network network=default,model=virtio \
    --graphics spice --video virtio \
    --noautoconsole >/dev/null

  echo "VM $NAME is booting the ISO (target disk: /dev/vda)."
  echo "  ./test-vm.sh view    to open its screen"
  echo "  ./test-vm.sh serve   to get the command for testing local changes"
}

# Run a command in the guest via the guest agent; prints its output and
# returns its exit code.
gexec() {
  local req pid st rc=0
  req=$(python3 -c 'import json,sys; print(json.dumps({"execute":"guest-exec","arguments":{"path":"/bin/bash","arg":["-c",sys.argv[1]],"capture-output":True}}))' "$1")
  pid=$(v qemu-agent-command "$NAME" "$req" | python3 -c 'import json,sys; print(json.load(sys.stdin)["return"]["pid"])') ||
    { echo "guest agent not reachable (VM still booting, or no qemu-guest-agent?)" >&2; return 1; }
  # The status reply holds all the output (base64), so it goes through a file.
  st=$(mktemp)
  while :; do
    v qemu-agent-command "$NAME" "{\"execute\":\"guest-exec-status\",\"arguments\":{\"pid\":$pid}}" >"$st"
    grep -q '"exited":true' "$st" && break
    sleep 0.5
  done
  python3 -c '
import base64, json, sys
r = json.load(open(sys.argv[1]))["return"]
sys.stdout.buffer.write(base64.b64decode(r.get("out-data", "")))
sys.stderr.buffer.write(base64.b64decode(r.get("err-data", "")))
sys.exit(r.get("exitcode", 0))' "$st" || rc=$?
  rm -f "$st"
  return "$rc"
}

pull_logs() {
  local out=$here/vm-logs/$(date +%Y%m%d-%H%M%S)
  mkdir -p "$out"
  # ISO side: install.sh's logs + archinstall's; target side (if mounted, or
  # when booted into the installed system): the post-install log.
  gexec 'tar -czf - --ignore-failed-read -C / \
      root/qyksys-logs var/log/archinstall \
      mnt/var/log/qyksys-post-install.log var/log/qyksys-post-install.log \
      2>/dev/null | base64 -w0' | base64 -d | tar -xzf - -C "$out"
  echo "Logs in $out:"
  (cd "$out" && find . -type f | sort)
}

# Type text into the VM's console (as keypresses), then Enter.
type_text() {
  local text=$1 c k i
  for ((i = 0; i < ${#text}; i++)); do
    c=${text:i:1}
    case $c in
      [a-z]) k=(KEY_${c^^}) ;;
      [A-Z]) k=(KEY_LEFTSHIFT KEY_$c) ;;
      [0-9]) k=(KEY_$c) ;;
      ' ') k=(KEY_SPACE) ;;
      .) k=(KEY_DOT) ;;
      /) k=(KEY_SLASH) ;;
      -) k=(KEY_MINUS) ;;
      _) k=(KEY_LEFTSHIFT KEY_MINUS) ;;
      =) k=(KEY_EQUAL) ;;
      :) k=(KEY_LEFTSHIFT KEY_SEMICOLON) ;;
      '|') k=(KEY_LEFTSHIFT KEY_BACKSLASH) ;;
      *) echo "can't type '$c'" >&2; return 1 ;;
    esac
    v send-key "$NAME" --codeset linux "${k[@]}" >/dev/null
  done
  v send-key "$NAME" --codeset linux KEY_ENTER >/dev/null
}

# Serve install.sh/config.json/post-install.sh plus a tiny "i" wrapper that
# points install.sh back at this server, then type the short command into
# the VM. The server is only needed until install.sh has fetched its files.
vm_theme() {
  local name=${1:-} q
  if [[ -z $name ]]; then gexec 'qyk-plymouth-theme list'; return; fi
  q=$(printf %q "$name")
  gexec "[[ -f /usr/share/plymouth/themes/$q/$q.plymouth ]] || qyk-plymouth-theme install $q"
  if [[ ${2:-} == --preview ]]; then
    gexec "setsid -f qyk-plymouth-theme preview $q 10 </dev/null >/dev/null 2>&1"
    echo "Showing $name on the VM screen; press Enter in the VM to end it."
  else
    gexec "qyk-plymouth-theme set $q"
    gexec 'setsid -f systemctl reboot </dev/null >/dev/null 2>&1' || true
    echo "Rebooting; $name shows at the passphrase prompt."
  fi
}

serve() {
  local ip dir cmd
  ip=$(v net-dumpxml default | sed -n "s/.*<ip address='\([^']*\)'.*/\1/p" | head -1)
  dir=$(mktemp -d)
  trap 'rm -rf "$dir"' EXIT
  for f in install.sh config.json post-install.sh hypr-defaults.lua noctalia-hyprland-colors.lua noctalia-templates.toml qyk-plymouth-theme make-arch-plymouth-themes.py qyk-plymouth-gallery plymouth-gallery.html plymouth-themes; do ln -s "$here/$f" "$dir/$f"; done
  cat >"$dir/i" <<EOF
export QYKSYS_RAW=http://$ip:$PORT
bash <(curl -fsSL \$QYKSYS_RAW/install.sh) "\$@"
EOF
  python3 -m http.server "$PORT" --bind "$ip" --directory "$dir" &
  local srv=$!
  until curl -fs -o /dev/null "http://$ip:$PORT/i"; do sleep 0.2; done

  cmd="curl -s $ip:$PORT/i | bash"
  if [[ ${1:-} != --no-type ]] && [[ $(v domstate "$NAME" 2>/dev/null) == running ]]; then
    echo "Typing into the VM: $cmd"
    type_text "$cmd"
  else
    echo "In the VM, run:  $cmd"
  fi
  echo "Serving $here on $ip:$PORT (Ctrl-C to stop once install.sh has started)"
  wait "$srv"
}

case ${1:-} in
  reset | create) shift; create_vm "$@" ;;
  delete) delete_vm ;;
  serve) shift; serve "$@" ;;
  type) shift; type_text "$*" ;;
  logs) pull_logs ;;
  exec) shift; gexec "$*" ;;
  start) v start "$NAME" ;;
  theme) shift; vm_theme "$@" ;;
  view) exec virt-manager --connect "$CONN" --show-domain-console "$NAME" ;;
  *) sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
