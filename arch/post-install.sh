#!/usr/bin/env bash
# Snapshot + bootable-rollback setup for vanilla Arch, modelled on Omarchy:
#   Btrfs + Snapper + Limine + limine-mkinitcpio-hook + limine-snapper-sync,
# with snap-pac (instead of Omarchy's update script) taking pre/post snapshots
# on every pacman transaction.
#
# Runs inside the new system: install.sh embeds it in archinstall's
# custom_commands, which archinstall executes via arch-chroot. It can also be
# re-run by hand on the installed system: sudo bash /root/qyksys/post-install.sh
set -euo pipefail

# ---- Settings ---------------------------------------------------------------
ESP=/boot
# Snapper "number" cleanup. snap-pac creates a pre AND a post snapshot per
# transaction, so 10 ~= the last five updates (Omarchy keeps five).
SNAPPER_NUMBER_LIMIT=10
SNAPPER_NUMBER_LIMIT_IMPORTANT=5
# Unified Kernel Images, built by limine-entry-tool (not archinstall, whose
# UKI option is off in config.json so the two don't both write UKIs to the ESP).
ENABLE_UKI=yes
# Graphical boot splash + LUKS passphrase prompt (Plymouth, theme "qyksys").
PLYMOUTH=${PLYMOUTH:-yes}
PLYMOUTH_THEME=qyksys
# Any of qyksys's own Arch-logo themes (arch-*, see arch/plymouth-gallery/)
# can be PLYMOUTH_THEME; it's copied from the repo, already built.
# Extra themes to download from github.com/adi1090x/plymouth-themes, e.g.
#   PLYMOUTH_EXTRA_THEMES=(circle hexagon_dots)
# Manage them later with qyk-plymouth-theme (list/install/preview/set).
PLYMOUTH_EXTRA_THEMES=()
# Omarchy's package infrastructure, used without installing Omarchy itself:
#   USE_OMARCHY_MIRROR - stable-mirror.omarchy.org as the ONLY Arch mirror: a
#       delayed snapshot of core/extra/multilib. Packages are Arch's own,
#       verified with Arch's keys. (config.json sets it for the install too.)
#   USE_OMARCHY_REPO   - add [omarchy] (pkgs.omarchy.org, signed with Omarchy's
#       key) AFTER the official repos, so it never replaces an Arch package of
#       the same name. Provides prebuilt AUR-type packages (brave-origin-bin,
#       google-chrome, kernels, ...) so they don't have to be built.
USE_OMARCHY_MIRROR=${USE_OMARCHY_MIRROR:-yes}
USE_OMARCHY_REPO=${USE_OMARCHY_REPO:-yes}
OMARCHY_MIRROR='https://stable-mirror.omarchy.org/$repo/os/$arch'
OMARCHY_REPO_URL='https://pkgs.omarchy.org/stable/$arch'
OMARCHY_KEY=40DFB630FF42BCFFB047046CF0134EE680CAC571
# Extra packages only [omarchy] has (official-repo packages go in config.json).
OMARCHY_EXTRA_PACKAGES=(brave-origin-bin google-chrome localsend yaru-icon-theme yay)
# Packages built from the AUR (no prebuilt copy in any enabled repo).
# thorium-browser-avx2-bin needs a CPU with AVX2; it's skipped otherwise.
AUR_PACKAGES=(thorium-browser-avx2-bin)
# Where the two Limine helper packages come from:
#   omarchy      - (default) prebuilt from [omarchy]; updates via pacman -Syu.
#                  Needs USE_OMARCHY_REPO=yes.
#   chaotic-once - prebuilt from Chaotic-AUR. The repo and its keys are added
#                  only for this install and removed afterwards.
#                  Later updates: sudo qyk-limine-helpers update
#   chaotic      - same, but [chaotic-aur] stays enabled (updates via -Syu)
#   aur          - build from AUR sources here. Pulls gradle + a JDK
#                  (removed afterwards) and a ~350 MB GraalVM toolchain.
PACKAGE_SOURCE=${PACKAGE_SOURCE:-omarchy}
LIMINE_PACKAGES=(limine-mkinitcpio-hook limine-snapper-sync) # build order matters
HELPER=/usr/local/sbin/qyk-limine-helpers
BUILD_USER=qyk-aurbuild
LOG=/var/log/qyksys-post-install.log
BACKUP_DIR=/root/qyksys-limine-backup
# -----------------------------------------------------------------------------

exec > >(tee -a "$LOG") 2>&1
log() { printf '\n==> %s\n' "$*"; }
warn() { printf 'WARNING: %s\n' "$*" >&2; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

[[ $EUID -eq 0 ]] || die "run as root"

# ---- 0. Sanity checks -------------------------------------------------------
log "Checking filesystem layout"
[[ $(findmnt -no FSTYPE /) == btrfs ]] || die "/ is not btrfs"
[[ $(findmnt -no FSTYPE "$ESP") == vfat ]] || die "$ESP is not a mounted FAT32 ESP"
root_subvol=$(findmnt -no OPTIONS / | tr ',' '\n' | sed -n 's/^subvol=//p')
[[ -n $root_subvol ]] || die "could not determine root subvolume"
root_subvol=/${root_subvol#/}
echo "root subvolume: $root_subvol"

current_hooks() {
  bash -c 'source /etc/mkinitcpio.conf
    for f in /etc/mkinitcpio.conf.d/*.conf; do [[ -e $f ]] && source "$f"; done
    echo "${HOOKS[*]}"'
}

# ---- 1. Kernel command line -------------------------------------------------
# limine-entry-tool must be told the cmdline; in a chroot /proc/cmdline is the
# ISO's. Prefer what archinstall wrote into its limine.conf, else derive it.
log "Determining kernel command line"
LIMINE_CONFS=()
# archinstall 4.x writes $ESP/EFI/arch-limine/limine.conf (EFI/BOOT if removable).
for f in "$ESP/limine.conf" "$ESP/limine/limine.conf" "$ESP/EFI/arch-limine/limine.conf" \
  "$ESP/EFI/limine/limine.conf" "$ESP/EFI/BOOT/limine.conf"; do
  [[ -f $f ]] && LIMINE_CONFS+=("$f")
done

cmdline=""
if [[ -f /etc/default/limine ]] && grep -q '^KERNEL_CMDLINE' /etc/default/limine; then
  echo "/etc/default/limine already has KERNEL_CMDLINE; keeping it"
else
  for f in "${LIMINE_CONFS[@]}"; do
    cmdline=$(grep -m1 -E '^[[:space:]]*(kernel_)?cmdline:' "$f" | sed -E 's/^[[:space:]]*(kernel_)?cmdline:[[:space:]]*//') || true
    [[ -n $cmdline ]] && { echo "from $f"; break; }
  done

  if [[ -z $cmdline ]]; then
    src=$(findmnt -no SOURCE / | sed 's/\[.*//')
    if [[ $src == /dev/mapper/* ]]; then
      name=${src#/dev/mapper/}
      backing=$(cryptsetup status "$name" | awk '/device:/ {print $2}')
      luks_uuid=$(blkid -s UUID -o value "$backing")
      if [[ " $(current_hooks) " == *" systemd "* ]]; then
        cmdline="rd.luks.name=$luks_uuid=$name rd.luks.options=$luks_uuid=discard root=/dev/mapper/$name"
      else
        cmdline="cryptdevice=UUID=$luks_uuid:$name:allow-discards root=/dev/mapper/$name"
      fi
    else
      cmdline="root=UUID=$(blkid -s UUID -o value "$src")"
    fi
    cmdline+=" rootflags=subvol=$root_subvol rootfstype=btrfs rw"
    echo "derived from mounts"
  fi
  # Make sure the subvolume is always passed; snapshot entries rewrite it.
  [[ $cmdline == *"subvol="* ]] || cmdline+=" rootflags=subvol=$root_subvol"

  # TRIM through LUKS: Btrfs discards on its own on SSDs (discard=async), but
  # dm-crypt drops those discards unless allowed. archinstall's cmdline doesn't
  # allow them, so add it (as Omarchy does). No fstrim.timer needed.
  # busybox encrypt hook: cryptdevice=<dev>:<name>[:options]
  if [[ $cmdline =~ cryptdevice=[^[:space:]]+ && $cmdline != *allow-discards* ]]; then
    cmdline=$(sed -E 's/(cryptdevice=[^[:space:]]+)/\1:allow-discards/' <<<"$cmdline")
  fi
  # systemd sd-encrypt hook
  if [[ $cmdline == *rd.luks.name=* && $cmdline != *rd.luks.options=* ]]; then
    luks_id=$(sed -E 's/.*rd\.luks\.name=([^=]+)=.*/\1/' <<<"$cmdline")
    cmdline+=" rd.luks.options=$luks_id=discard"
  fi
fi

# Plymouth only takes over the screen with "splash" on the cmdline. console=tty0
# stops systemd-stub (the UKI's EFI stub) from adding a serial console= when it
# finds one (always in a libvirt VM); with a serial console active, Plymouth
# falls back to its text mode.
if [[ -n $cmdline && $PLYMOUTH == yes ]]; then
  [[ $cmdline == *console=* ]] || cmdline+=" console=tty0"
  [[ " $cmdline " == *" quiet "* ]] || cmdline+=" quiet"
  [[ " $cmdline " == *" splash "* ]] || cmdline+=" splash"
fi
[[ -n $cmdline ]] && echo "cmdline: $cmdline"

# ---- 2. Snapper -------------------------------------------------------------
log "Configuring Snapper (root only, no timeline)"
# Installed here rather than through archinstall's snapshot option: archinstall
# 4.5 drops btrfs_options from the loaded config when its menu is used.
pacman -S --needed --noconfirm snapper
if [[ ! -f /etc/snapper/configs/root ]]; then
  snapper --no-dbus -c root create-config /
fi
# Like Omarchy, keep /home out of snapshots so rollbacks never touch user files
# (archinstall's own snapper option would also create a "home" config).
if [[ -f /etc/snapper/configs/home ]]; then
  snapper --no-dbus -c home delete-config
fi
snapper --no-dbus -c root set-config \
  "NUMBER_CLEANUP=yes" "NUMBER_MIN_AGE=0" \
  "NUMBER_LIMIT=$SNAPPER_NUMBER_LIMIT" "NUMBER_LIMIT_IMPORTANT=$SNAPPER_NUMBER_LIMIT_IMPORTANT" \
  "TIMELINE_CREATE=no" "TIMELINE_CLEANUP=no"
mkdir -p /etc/conf.d
echo 'SNAPPER_CONFIGS="root"' >/etc/conf.d/snapper
systemctl disable snapper-timeline.timer >/dev/null 2>&1 || true
systemctl enable snapper-cleanup.timer

# Where do snapshots live? Nested (@/.snapshots, the Omarchy layout) or a
# separate @.snapshots subvolume mounted at /.snapshots?
snapshots_path="$root_subvol/.snapshots"
if findmnt -no OPTIONS /.snapshots >/dev/null 2>&1; then
  s=$(findmnt -no OPTIONS /.snapshots | tr ',' '\n' | sed -n 's/^subvol=//p')
  [[ -n $s ]] && snapshots_path=/${s#/}
fi
echo "snapshots subvolume: $snapshots_path"

# ---- 2b. Package sources: Omarchy mirror and [omarchy] repo -----------------
if [[ $USE_OMARCHY_MIRROR == yes ]]; then
  log "Using the Omarchy stable mirror only"
  [[ -f /etc/pacman.d/mirrorlist.qyksys-orig ]] || cp -a /etc/pacman.d/mirrorlist /etc/pacman.d/mirrorlist.qyksys-orig
  # A single server: mixing in current Arch mirrors would defeat the delay.
  printf '# Delayed snapshot of the official Arch repos (Arch-signed packages).\n# Original list: /etc/pacman.d/mirrorlist.qyksys-orig\nServer = %s\n' \
    "$OMARCHY_MIRROR" >/etc/pacman.d/mirrorlist
fi

if [[ $USE_OMARCHY_REPO == yes ]]; then
  log "Adding the [omarchy] package repo (after the official repos)"
  if ! grep -q '^\[omarchy\]' /etc/pacman.conf; then
    pacman-key --recv-keys "$OMARCHY_KEY" --keyserver keys.openpgp.org
    pacman-key --lsign-key "$OMARCHY_KEY"
    # Appended at the end = lowest priority. Default SigLevel applies, so every
    # package must carry a valid signature from a trusted key.
    printf '\n[omarchy]\nServer = %s\n' "$OMARCHY_REPO_URL" >>/etc/pacman.conf
  fi
  pacman -Sy
  # Keeps Omarchy's key current through normal updates.
  pacman -S --needed --noconfirm omarchy-keyring
elif [[ $PACKAGE_SOURCE == omarchy ]]; then
  die "PACKAGE_SOURCE=omarchy needs USE_OMARCHY_REPO=yes"
fi

# ---- 3. Fetch the Limine helper packages (before touching the boot config) --
# Nothing is installed yet: if this step fails, archinstall's boot setup is
# untouched and the system still boots.
build_dir=""
built=()
cleanup() {
  if id "$BUILD_USER" >/dev/null 2>&1; then userdel -r "$BUILD_USER" >/dev/null 2>&1 || true; fi
  rm -f /etc/sudoers.d/99-$BUILD_USER
  [[ -n $build_dir ]] && rm -rf "$build_dir"
  [[ -n ${aur_dir:-} ]] && rm -rf "$aur_dir"
  # chaotic-once: never leave the temporary repo behind, even on failure.
  # (Only removes it if this script's helper added it.)
  if [[ $PACKAGE_SOURCE == chaotic-once && -x $HELPER ]]; then "$HELPER" remove || true; fi
  # pacman-key leaves a gpg-agent running, which keeps the chroot busy.
  gpgconf --homedir /etc/pacman.d/gnupg --kill all >/dev/null 2>&1 || true
  return 0
}
trap cleanup EXIT

missing=()
for p in "${LIMINE_PACKAGES[@]}"; do pacman -Q "$p" >/dev/null 2>&1 || missing+=("$p"); done

# Helper that enables Chaotic-AUR only for the duration of a command. Installed
# on the system so the two packages can be updated the same way later.
if [[ $PACKAGE_SOURCE == chaotic* ]]; then
log "Installing $HELPER"
install -d "$(dirname "$HELPER")"
cat >"$HELPER" <<'HELPER_EOF'
#!/usr/bin/env bash
# qyk-limine-helpers: install/upgrade limine-mkinitcpio-hook and
# limine-snapper-sync from Chaotic-AUR without leaving Chaotic-AUR enabled.
#   qyk-limine-helpers update   enable repo, pacman -Syu + the two packages, disable repo
#   qyk-limine-helpers add      enable repo (+ keys) only
#   qyk-limine-helpers remove   disable repo, remove its keys/keyring/mirrorlist
# "remove" only undoes what "add" did: a Chaotic-AUR setup that existed before
# is left alone.
set -euo pipefail
KEY=3056513887B78AEB
CDN=https://cdn-mirror.chaotic.cx/chaotic-aur
PKGS=(limine-mkinitcpio-hook limine-snapper-sync)
MARKER=/var/lib/qyk-limine-helpers.chaotic-added
KEYRING=/usr/share/pacman/keyrings/chaotic.gpg
[[ $EUID -eq 0 ]] || { echo "run as root" >&2; exit 1; }

add() {
  grep -q '^\[chaotic-aur\]' /etc/pacman.conf && return 0
  touch "$MARKER"
  pacman-key --recv-key "$KEY" --keyserver keyserver.ubuntu.com
  pacman-key --lsign-key "$KEY"
  pacman -U --noconfirm "$CDN/chaotic-keyring.pkg.tar.zst" "$CDN/chaotic-mirrorlist.pkg.tar.zst"
  printf '\n[chaotic-aur]\nInclude = /etc/pacman.d/chaotic-mirrorlist\n' >>/etc/pacman.conf
}

remove() {
  [[ -f $MARKER ]] || return 0
  sed -i '/^\[chaotic-aur\]$/,/^Include = \/etc\/pacman\.d\/chaotic-mirrorlist$/d' /etc/pacman.conf
  # chaotic-keyring trusts Chaotic's master keys and their signing subkeys;
  # collect every fingerprint before the keyring file goes away.
  local fprs=() tmp
  if [[ -f $KEYRING ]]; then
    tmp=$(mktemp -d)
    mapfile -t fprs < <(gpg --homedir "$tmp" --show-keys --with-colons "$KEYRING" 2>/dev/null | awk -F: '$1=="fpr"{print $10}')
    rm -rf "$tmp"
  fi
  pacman -Rns --noconfirm chaotic-keyring chaotic-mirrorlist >/dev/null 2>&1 || true
  for f in "${fprs[@]}" "$KEY"; do pacman-key --delete "$f" >/dev/null 2>&1 || true; done
  rm -f /var/lib/pacman/sync/chaotic-aur.{db,db.sig,files,files.sig}
  gpgconf --homedir /etc/pacman.d/gnupg --kill all >/dev/null 2>&1 || true
  rm -f "$MARKER"
  echo "Chaotic-AUR removed again."
}

case ${1:-update} in
  add) add; pacman -Sy ;;
  remove) remove ;;
  update)
    add
    trap remove EXIT
    pacman -Syu --needed --noconfirm "${PKGS[@]}"
    ;;
  *) echo "usage: $0 [update|add|remove]" >&2; exit 1 ;;
esac
HELPER_EOF
chmod 0755 "$HELPER"
fi

if ((${#missing[@]})) && [[ $PACKAGE_SOURCE == omarchy ]]; then
  log "Downloading from [omarchy]: ${missing[*]}"
  pacman -Sw --noconfirm "${missing[@]}" ||
    die "could not download from [omarchy]; re-run with PACKAGE_SOURCE=chaotic-once or aur"
elif ((${#missing[@]})) && [[ $PACKAGE_SOURCE == chaotic || $PACKAGE_SOURCE == chaotic-once ]]; then
  log "Enabling Chaotic-AUR ($PACKAGE_SOURCE) and downloading: ${missing[*]}"
  "$HELPER" add
  pacman -Sw --noconfirm "${missing[@]}" ||
    die "could not download from Chaotic-AUR; re-run with PACKAGE_SOURCE=aur to build from source"
  # Permanent mode: forget the marker so a later "remove" won't undo it.
  if [[ $PACKAGE_SOURCE == chaotic ]]; then rm -f /var/lib/qyk-limine-helpers.chaotic-added; fi
elif ((${#missing[@]})) && [[ $PACKAGE_SOURCE == aur ]]; then
  log "Building AUR packages: ${missing[*]}"
  pacman -S --needed --noconfirm base-devel git
  id "$BUILD_USER" >/dev/null 2>&1 || useradd -m -s /bin/bash "$BUILD_USER"
  echo "$BUILD_USER ALL=(ALL) NOPASSWD: /usr/bin/pacman" >/etc/sudoers.d/99-$BUILD_USER
  chmod 0440 /etc/sudoers.d/99-$BUILD_USER
  build_dir=$(sudo -u "$BUILD_USER" mktemp -d)
  sudo -u "$BUILD_USER" mkdir -p "$build_dir/src-cache"
  for p in "${missing[@]}"; do
    # Shared SRCDEST: both PKGBUILDs use the same GraalVM tarball, so it is
    # downloaded once. Timing goes to the log.
    start=$SECONDS
    sudo -u "$BUILD_USER" bash -euc "
      export SRCDEST='$build_dir/src-cache'
      cd '$build_dir'
      git clone --depth 1 'https://aur.archlinux.org/$p.git'
      cd '$p'
      makepkg -sr --noconfirm
    "
    echo "built $p in $((SECONDS - start))s"
  done
  built=("$build_dir"/*/*.pkg.tar.zst)
  [[ -e ${built[0]} ]] || die "AUR build produced no packages"
elif ((${#missing[@]})); then
  die "PACKAGE_SOURCE must be 'omarchy', 'chaotic-once', 'chaotic' or 'aur' (got '$PACKAGE_SOURCE')"
fi

# ---- 4a. Plymouth: graphical splash and LUKS passphrase prompt --------------
# Before step 4: installing plymouth rebuilds the initramfs, which would fail
# if the btrfs-overlayfs hook were already configured but not yet installed.
if [[ $PLYMOUTH == yes ]]; then
  log "Setting up Plymouth (theme: $PLYMOUTH_THEME)"
  pacman -S --needed --noconfirm plymouth

  # Minimal theme: a flat background with text only, no image files. Fonts
  # come from the Font= line (the plymouth hook copies it into the initramfs).
  theme_dir=/usr/share/plymouth/themes/$PLYMOUTH_THEME
  install -d "$theme_dir"
  cat >"$theme_dir/$PLYMOUTH_THEME.plymouth" <<EOF
[Plymouth Theme]
Name=qyksys
Description=Minimal qyksys splash and passphrase prompt.
ModuleName=script

[script]
ImageDir=$theme_dir
ScriptFile=$theme_dir/$PLYMOUTH_THEME.script
ConsoleLogBackgroundColor=0x141419
Font=Sans 14
MonospaceFont=Monospace 12
EOF
  cat >"$theme_dir/$PLYMOUTH_THEME.script" <<'EOF'
# Minimal qyksys Plymouth theme. Colours are 0..1 RGB.
Window.SetBackgroundTopColor(0.08, 0.08, 0.10);
Window.SetBackgroundBottomColor(0.08, 0.08, 0.10);

fun center_x(img) {
  return Window.GetX() + Window.GetWidth() / 2 - img.GetWidth() / 2;
}
cy = Window.GetY() + Window.GetHeight() / 2;

title_img = Image.Text("qyksys", 0.90, 0.90, 0.95, 1, "Sans 28");
title = Sprite(title_img);
title.SetPosition(center_x(title_img), cy - 120, 10);

label = Sprite();
bullets = Sprite();
message = Sprite();

fun display_password_callback(prompt, count) {
  label_img = Image.Text("Enter passphrase to unlock", 0.65, 0.65, 0.72, 1, "Sans 14");
  label.SetImage(label_img);
  label.SetPosition(center_x(label_img), cy - 20, 10);
  label.SetOpacity(1);

  text = "_";
  if (count > 0) {
    text = "";
    i = 0;
    while (i < count) {
      text = text + "*";
      i = i + 1;
    }
  }
  bullets_img = Image.Text(text, 0.90, 0.90, 0.95, 1, "Sans 20");
  bullets.SetImage(bullets_img);
  bullets.SetPosition(center_x(bullets_img), cy + 20, 10);
  bullets.SetOpacity(1);
}

fun display_normal_callback() {
  label.SetOpacity(0);
  bullets.SetOpacity(0);
}

fun display_message_callback(text) {
  message_img = Image.Text(text, 0.65, 0.65, 0.72, 1, "Sans 12");
  message.SetImage(message_img);
  message.SetPosition(center_x(message_img), Window.GetY() + Window.GetHeight() - 60, 10);
  message.SetOpacity(1);
}

fun hide_message_callback(text) {
  message.SetOpacity(0);
}

Plymouth.SetDisplayPasswordFunction(display_password_callback);
Plymouth.SetDisplayNormalFunction(display_normal_callback);
Plymouth.SetDisplayMessageFunction(display_message_callback);
Plymouth.SetHideMessageFunction(hide_message_callback);
EOF
  # Theme manager: install / preview without rebooting / switch boot theme.
  src_dir=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")
  if [[ -f $src_dir/qyk-plymouth-theme ]]; then
    install -Dm755 "$src_dir/qyk-plymouth-theme" /usr/local/bin/qyk-plymouth-theme
    # Local gallery of all themes (opens in your browser from disk).
    if [[ -f $src_dir/qyk-plymouth-gallery && -f $src_dir/plymouth-gallery.html ]]; then
      install -Dm755 "$src_dir/qyk-plymouth-gallery" /usr/local/bin/qyk-plymouth-gallery
      install -Dm644 "$src_dir/plymouth-gallery.html" /usr/local/share/qyksys/plymouth/plymouth-gallery.html
    fi
    if [[ -f $src_dir/make-arch-plymouth-themes.py ]]; then
      install -Dm755 "$src_dir/make-arch-plymouth-themes.py" /usr/local/share/qyksys/plymouth/make-arch-plymouth-themes.py
      if [[ -d $src_dir/plymouth-themes ]]; then
        rm -rf /usr/local/share/qyksys/plymouth/plymouth-themes
        cp -r "$src_dir/plymouth-themes" /usr/local/share/qyksys/plymouth/plymouth-themes
      fi
    fi
    # The chosen Arch-logo theme; the rest install later with qyk-plymouth-theme.
    if [[ $PLYMOUTH_THEME == arch-* ]]; then
      qyk-plymouth-theme install "$PLYMOUTH_THEME" || warn "could not install Plymouth theme $PLYMOUTH_THEME"
    fi
    if ((${#PLYMOUTH_EXTRA_THEMES[@]})); then
      qyk-plymouth-theme install "${PLYMOUTH_EXTRA_THEMES[@]}" || warn "could not download extra Plymouth themes"
    fi
  fi
  [[ -f /usr/share/plymouth/themes/$PLYMOUTH_THEME/$PLYMOUTH_THEME.plymouth ]] ||
    { warn "Plymouth theme $PLYMOUTH_THEME not installed; using qyksys"; PLYMOUTH_THEME=qyksys; }
  plymouth-set-default-theme "$PLYMOUTH_THEME"

  # Initramfs: plymouth right after udev/systemd (before the encrypt hook asks
  # for the passphrase), kms so the GPU driver is up in time, and NVIDIA's
  # modules early (kms doesn't cover them).
  nvidia_modules=""
  for d in /sys/bus/pci/devices/*; do
    [[ $(<"$d/class") == 0x03* && $(<"$d/vendor") == 0x10de ]] && nvidia_modules="nvidia nvidia_modeset nvidia_uvm nvidia_drm"
  done
  cat >/etc/mkinitcpio.conf.d/80-plymouth.conf <<EOF
# Managed by qyksys post-install.sh: Plymouth boot splash / passphrase prompt.
_new=()
for _h in "\${HOOKS[@]}"; do
  [[ \$_h == plymouth ]] && continue
  _new+=("\$_h")
  [[ \$_h == systemd || \$_h == udev ]] && _new+=(plymouth)
  [[ \$_h == modconf && " \${HOOKS[*]} " != *" kms "* ]] && _new+=(kms)
done
[[ " \${_new[*]} " == *" plymouth "* ]] || _new=("\${_new[0]}" plymouth "\${_new[@]:1}")
HOOKS=("\${_new[@]}")
unset _new _h
MODULES+=($nvidia_modules)
EOF
  echo "HOOKS now: $(current_hooks)"

  # Re-run on an existing install: add the same options to the saved cmdline.
  if [[ -z $cmdline && -f /etc/default/limine ]]; then
    grep -q '^KERNEL_CMDLINE.*console=' /etc/default/limine ||
      sed -i -E '/^KERNEL_CMDLINE\[default\]=/ s/"$/ console=tty0"/' /etc/default/limine
    grep -q '^KERNEL_CMDLINE.*splash' /etc/default/limine ||
      sed -i -E '/^KERNEL_CMDLINE\[default\]=/ s/"$/ quiet splash"/' /etc/default/limine
  fi
fi

# ---- 4. mkinitcpio: boot read-only snapshots through an overlay -------------
log "Adding btrfs-overlayfs initramfs hook"
cat >/etc/mkinitcpio.conf.d/90-btrfs-overlayfs.conf <<'EOF'
# Lets Limine boot read-only Snapper snapshots (writes go to a tmpfs overlay).
# systemd-based initramfs needs sd-btrfs-overlayfs; busybox needs btrfs-overlayfs.
_ov=btrfs-overlayfs
[[ " ${HOOKS[*]} " == *" systemd "* ]] && _ov=sd-btrfs-overlayfs
if [[ " ${HOOKS[*]} " != *" $_ov "* ]]; then
  _new=()
  for _h in "${HOOKS[@]}"; do
    _new+=("$_h")
    [[ $_h == filesystems ]] && _new+=("$_ov")
  done
  [[ " ${_new[*]} " == *" $_ov "* ]] || _new+=("$_ov")
  HOOKS=("${_new[@]}")
fi
unset _ov _new _h
EOF
echo "HOOKS now: $(current_hooks)"

# ---- 5. Limine entry-tool / snapper-sync configuration ----------------------
log "Writing /etc/default/limine"
if [[ -n $cmdline ]]; then
  cat >/etc/default/limine <<EOF
# Managed by qyksys post-install.sh. Apply changes with: sudo limine-update
ESP_PATH="$ESP"
TARGET_OS_NAME="Arch Linux"
KERNEL_CMDLINE[default]="$cmdline"
ENABLE_UKI=$ENABLE_UKI
ENABLE_VERIFICATION=yes
ENABLE_LIMINE_FALLBACK=yes
BOOT_ORDER="*, *fallback, Snapshots"

# limine-snapper-sync
ROOT_SUBVOLUME_PATH="$root_subvol"
ROOT_SNAPSHOTS_PATH="$snapshots_path"
LIMIT_USAGE_PERCENT=85
MAX_SNAPSHOT_ENTRIES=auto
# snap-pac makes pre+post pairs; only the "pre" (state before the update) is
# worth booting, and skipping "post" halves ESP usage.
EXCLUDE_SNAPSHOT_TYPES="post"
RESTORE_METHOD=replace
SNAPSHOT_FORMAT_CHOICE=2
EOF
fi

# Back up archinstall's Limine config(s) and start /boot/limine.conf clean, so
# limine-entry-tool owns every entry (no duplicate "Arch Linux" entries and no
# alternative config overriding the managed one).
log "Handing $ESP/limine.conf over to limine-entry-tool"
mkdir -p "$BACKUP_DIR"
for f in "${LIMINE_CONFS[@]}"; do
  cp -a "$f" "$BACKUP_DIR/$(echo "${f#/}" | tr / _)"
done
if ! grep -q 'machine-id' "$ESP/limine.conf" 2>/dev/null; then
  for f in "${LIMINE_CONFS[@]}"; do rm -f "$f"; done
  cat >"$ESP/limine.conf" <<'EOF'
### https://github.com/limine-bootloader/limine/blob/trunk/CONFIG.md
### Entries below are generated by limine-entry-tool / limine-snapper-sync.
timeout: 3
# Entry 1 is the "Arch Linux" folder, entry 2 its first kernel.
default_entry: 2
interface_branding: Arch Linux
hash_mismatch_panic: no
EOF
fi

restore_limine() {
  warn "restoring archinstall's Limine config from $BACKUP_DIR"
  for b in "$BACKUP_DIR"/*; do
    [[ -e $b ]] || continue
    cp -a "$b" "/$(basename "$b" | tr _ /)"
  done
}

# ---- 6. Install packages and generate boot entries --------------------------
if ((${#missing[@]})); then
  log "Installing ${missing[*]} ($PACKAGE_SOURCE)"
  if [[ $PACKAGE_SOURCE == chaotic* || $PACKAGE_SOURCE == omarchy ]]; then
    pacman -S --noconfirm --needed "${missing[@]}" || { restore_limine; die "pacman -S failed"; }
    if [[ $PACKAGE_SOURCE == chaotic-once ]]; then
      log "Removing temporary Chaotic-AUR repo and keys"
      "$HELPER" remove
    fi
  else
    pacman -U --noconfirm --needed "${built[@]}" || { restore_limine; die "pacman -U failed"; }
  fi
fi

log "Deploying Limine EFI binary and generating entries"
limine-install || warn "limine-install failed (no EFI vars in this environment?); fallback BOOTX64.EFI is still deployed by limine-update"
limine-update || { restore_limine; die "limine-update failed"; }
grep -q 'machine-id' "$ESP/limine.conf" || { restore_limine; die "limine.conf has no generated entries"; }

systemctl enable limine-snapper-sync.service

# ---- 6b. Extra packages from [omarchy] -----------------------------------------
if ((${#OMARCHY_EXTRA_PACKAGES[@]})); then
  log "Installing extra packages: ${OMARCHY_EXTRA_PACKAGES[*]}"
  pacman -S --needed --noconfirm "${OMARCHY_EXTRA_PACKAGES[@]}" || warn "some extra packages failed to install"
fi

# ---- 7. AUR packages -----------------------------------------------------------
aur=()
for p in "${AUR_PACKAGES[@]}"; do
  pacman -Q "$p" >/dev/null 2>&1 && continue
  if [[ $p == *avx2* ]] && ! grep -qw avx2 /proc/cpuinfo; then
    warn "skipping $p: this CPU has no AVX2"
    continue
  fi
  aur+=("$p")
done
if ((${#aur[@]})); then
  log "Building from the AUR: ${aur[*]}"
  id "$BUILD_USER" >/dev/null 2>&1 || useradd -m -s /bin/bash "$BUILD_USER"
  echo "$BUILD_USER ALL=(ALL) NOPASSWD: /usr/bin/pacman" >/etc/sudoers.d/99-$BUILD_USER
  chmod 0440 /etc/sudoers.d/99-$BUILD_USER
  aur_dir=$(sudo -u "$BUILD_USER" mktemp -d)
  for p in "${aur[@]}"; do
    if sudo -u "$BUILD_USER" bash -euc "
        cd '$aur_dir'
        git clone --depth 1 'https://aur.archlinux.org/$p.git'
        cd '$p'
        makepkg -sr --noconfirm
      "; then
      pacman -U --needed --noconfirm "$aur_dir/$p"/*.pkg.tar.zst || warn "could not install $p"
    else
      warn "could not build $p"
    fi
  done
fi

# ---- 7a. Noctalia autostart -----------------------------------------------------
# Hyprland's default config starts no shell. uwsm (which SDDM uses to start
# Hyprland) runs XDG autostart entries, so a system-wide entry starts Noctalia
# for every user without touching their hyprland.lua.
if pacman -Q noctalia >/dev/null 2>&1; then
  log "Autostarting Noctalia in Hyprland sessions"
  cat >/etc/xdg/autostart/noctalia.desktop <<'EOF'
[Desktop Entry]
Type=Application
Name=Noctalia
Comment=Noctalia desktop shell (added by qyksys post-install.sh)
Exec=noctalia
OnlyShowIn=Hyprland;
EOF
fi

# ---- 7a1. Hyprland config -------------------------------------------------------
# Shared defaults (scrolling layout, Noctalia bindings, look) live in one
# managed file; each user's hyprland.lua just loads it, then their own changes.
# Replaces Hyprland's autogenerated config (and its warning banner).
src_dir=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")
if [[ -f $src_dir/hypr-defaults.lua && -f $src_dir/noctalia-hyprland-colors.lua && -f $src_dir/noctalia-templates.toml ]]; then
  log "Installing Hyprland defaults"
  install -Dm644 "$src_dir/hypr-defaults.lua" /usr/local/share/qyksys/hypr/defaults.lua
  user_conf=$(mktemp)
  cat >"$user_conf" <<'EOF'
-- qyksys defaults: scrolling layout, Noctalia bindings, look and feel.
-- (/usr/local/share/qyksys/hypr/defaults.lua, managed by qyksys)
dofile("/usr/local/share/qyksys/hypr/defaults.lua")

-- Your own settings go below; they override the defaults above.
EOF
  install -Dm644 "$user_conf" /etc/skel/.config/hypr/hyprland.lua
  # Noctalia theme templates: GTK colours, and Hyprland border colours via the
  # qyksys template (two-tone gradient; see defaults.lua).
  install -Dm644 "$src_dir/noctalia-hyprland-colors.lua" /usr/local/share/qyksys/noctalia/hyprland-colors.lua
  install -Dm644 "$src_dir/noctalia-templates.toml" /etc/skel/.config/noctalia/qyksys.toml
  # Ghostty: Fira Code.
  install -d /etc/skel/.config/ghostty
  [[ -f /etc/skel/.config/ghostty/config ]] || printf 'font-family = FiraCode Nerd Font\n' >/etc/skel/.config/ghostty/config
  # Existing users (archinstall creates them before this runs): only replace a
  # missing or autogenerated config, never one you've written.
  while IFS=: read -r name _ uid gid _ home _; do
    ((uid >= 1000 && uid < 60000)) && [[ -d $home ]] || continue
    f=$home/.config/hypr/hyprland.lua
    if [[ ! -f $f ]] || grep -q 'autogenerated = true' "$f"; then
      [[ -f $f ]] && mv "$f" "$f.autogenerated.bak"
      install -Dm644 -o "$uid" -g "$gid" "$user_conf" "$f"
      echo "  $f"
    fi
    for rel in .config/noctalia/qyksys.toml .config/ghostty/config; do
      [[ -e $home/$rel ]] || install -Dm644 -o "$uid" -g "$gid" "/etc/skel/$rel" "$home/$rel"
    done
    chown "$uid:$gid" "$home/.config" "$home"/.config/{hypr,noctalia,ghostty}
  done </etc/passwd
  rm -f "$user_conf"
else
  warn "hypr-defaults.lua / noctalia-* files not found next to this script; Hyprland config skipped"
fi

# ---- 7a2. Login screen: greetd + noctalia-greeter -------------------------------
# archinstall has no option for this greeter (config.json sets greeter: null and
# lists the packages), so greetd is configured here.
if pacman -Q greetd noctalia-greeter >/dev/null 2>&1; then
  log "Login screen: greetd + noctalia-greeter"
  # PAM runtime module, /var/lib/noctalia-greeter, greeter.toml.
  GREETER_USER=greeter /usr/share/noctalia-greeter/setup_greeter_system.sh
  # One session, "Hyprland": started through uwsm (which runs XDG autostart,
  # i.e. Noctalia) by a wrapper that blanks the console and sends uwsm's output
  # to the journal, so nothing flashes up between the greeter and Hyprland.
  cat >/usr/local/bin/qyk-hyprland-session <<'EOF'
#!/bin/sh
# Hyprland via uwsm, without console text during the greeter -> Hyprland
# handoff: blank the VT, hide its cursor, send uwsm output to the journal
# (journalctl -t uwsm-session). Installed by qyksys post-install.sh.
printf '\033[2J\033[H\033[?25l'
exec systemd-cat -t uwsm-session uwsm start -e -D Hyprland -N Hyprland -- start-hyprland
EOF
  chmod 0755 /usr/local/bin/qyk-hyprland-session
  install -d /usr/local/share/wayland-sessions
  cat >/usr/local/share/wayland-sessions/qyksys-hyprland.desktop <<'EOF'
[Desktop Entry]
Type=Application
Name=Hyprland
Comment=Hyprland (uwsm-managed), started quietly by qyksys
Exec=/usr/local/bin/qyk-hyprland-session
DesktopNames=Hyprland
EOF
  # Drop the stock "Hyprland" / "Hyprland (uwsm-managed)" entries, now and on
  # every hyprland/uwsm update. (The greeter ignores Hidden= overrides.)
  stock=(usr/share/wayland-sessions/hyprland.desktop usr/share/wayland-sessions/hyprland-uwsm.desktop)
  grep -q '^NoExtract.*wayland-sessions/hyprland' /etc/pacman.conf ||
    sed -i "/^\[options\]/a NoExtract = ${stock[*]}" /etc/pacman.conf
  for f in "${stock[@]}"; do rm -f "/$f"; done
  toml=/var/lib/noctalia-greeter/greeter.toml
  grep -q '^\[session\]' "$toml" || printf '\n[session]\ndefault = "Hyprland"\n' >>"$toml"
  # Unlock gnome-keyring with the login password (browsers keep passwords there).
  if [[ -f /usr/lib/security/pam_gnome_keyring.so ]] && ! grep -q pam_gnome_keyring /etc/pam.d/greetd; then
    sed -i '/^auth.*include.*system-local-login/a auth       optional     pam_gnome_keyring.so' /etc/pam.d/greetd
    printf 'session    optional     pam_gnome_keyring.so auto_start\n' >>/etc/pam.d/greetd
  fi
  cat >/etc/greetd/config.toml <<'EOF'
[terminal]
vt = 1

[default_session]
command = "/usr/bin/noctalia-greeter-session"
user = "greeter"
EOF
  systemctl disable sddm.service >/dev/null 2>&1 || true
  systemctl enable greetd.service
fi

# ---- 7a3. Desktop extras --------------------------------------------------------
log "Desktop extras: services, automount, shell prompt, fonts"
systemctl enable power-profiles-daemon.service plocate-updatedb.timer >/dev/null 2>&1 || true
# Automount USB drives (udiskie has no autostart entry of its own).
if pacman -Q udiskie >/dev/null 2>&1; then
  cat >/etc/xdg/autostart/udiskie.desktop <<'EOF'
[Desktop Entry]
Type=Application
Name=udiskie
Comment=Automount removable drives (added by qyksys post-install.sh)
Exec=udiskie
OnlyShowIn=Hyprland;
EOF
fi
# Fira Code as the default monospace font.
cat >/etc/fonts/conf.d/99-qyksys-monospace.conf <<'EOF'
<?xml version="1.0"?>
<!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">
<!-- qyksys: Fira Code as the default monospace font. -->
<fontconfig>
  <alias binding="strong">
    <family>monospace</family>
    <prefer><family>FiraCode Nerd Font</family></prefer>
  </alias>
</fontconfig>
EOF
# Interactive bash: starship prompt, zoxide (z), mise.
if ! grep -q 'qyksys shell tools' /etc/bash.bashrc; then
  cat >>/etc/bash.bashrc <<'EOF'

# qyksys shell tools (added by post-install.sh)
command -v starship >/dev/null && eval "$(starship init bash)"
command -v zoxide >/dev/null && eval "$(zoxide init bash)"
command -v mise >/dev/null && eval "$(mise activate bash)"
EOF
fi

# ---- 7b. VM guest agent --------------------------------------------------------
# Lets the host run commands / pull logs (arch/test-vm.sh) in a test VM.
if systemd-detect-virt -q --vm; then
  log "VM detected: installing qemu-guest-agent"
  pacman -S --needed --noconfirm qemu-guest-agent || warn "could not install qemu-guest-agent"
fi

# ---- 8. Snapshots on every pacman transaction -------------------------------
# Installed last so the setup itself doesn't spawn snapshot pairs.
log "Installing snap-pac and kernel-modules-hook"
pacman -S --needed --noconfirm snap-pac kernel-modules-hook
systemctl enable linux-modules-cleanup.service >/dev/null 2>&1 || true

log "Creating baseline snapshot"
snapper --no-dbus -c root create -t single -c number \
  -d "Fresh install (qyksys)" --userdata important=yes
limine-snapper-sync || warn "limine-snapper-sync failed now; it will run on next boot"

log "Done"
echo "Log: $LOG    archinstall's Limine config backup: $BACKUP_DIR"
