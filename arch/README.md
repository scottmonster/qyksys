# Vanilla Arch with Omarchy-style snapshots and rollback

Omarchy's snapshot and recovery stack on plain Arch. It uses Omarchy's package mirror and repo, but none of Omarchy's desktop or config. This targets **archinstall 4.5**, the version in `extra` as of 2026-11. The config was checked against archinstall's 4.5 source.

## What gets installed

| Area | Setting | Set by |
|---|---|---|
| Disk | 4 GiB FAT32 ESP at `/boot`, Btrfs (zstd) `@ @home @log @pkg`, LUKS2 on root | `install.sh` → archinstall |
| Boot | Limine; UKIs built by limine-entry-tool | archinstall + `post-install.sh` |
| Kernels | `linux`, `linux-lts` | `config.json` |
| CPU microcode | `intel-ucode` or `amd-ucode`, picked automatically from the CPU (skipped in VMs) | archinstall |
| TRIM | Btrfs discards automatically on SSDs; `allow-discards` lets that through LUKS (no `fstrim.timer`) | `post-install.sh` |
| GPU | `nvidia-open-dkms` (Turing+) + Intel Mesa/Vulkan/VA-API + `nvidia-prime` | `config.json` |
| Desktop | Hyprland (systemd-logind seat, via uwsm), Noctalia (autostarted via `/etc/xdg/autostart`) | `config.json` + `post-install.sh` |
| Hyprland config | Scrolling layout; Noctalia for launcher/menus/OSD; per-monitor workspaces (SUPER+1-0 switches all monitors); two-tone gradient borders in the Noctalia theme's colours; shared defaults + per-user overrides | `hypr-defaults.lua` + `post-install.sh` |
| Theming | Noctalia templates for GTK 3/4 and Hyprland borders (`noctalia-templates.toml`, `noctalia-hyprland-colors.lua`) | `post-install.sh` |
| Apps | Brave Origin (SUPER+SHIFT+B), Google Chrome, Thorium (AUR build, AVX2 CPUs), Zed, LocalSend, mpv, imv, Ghostty, Nautilus | `config.json` + `post-install.sh` |
| Desktop basics | xdg-desktop-portal-gtk, gnome-keyring (unlocked at login), wl-clipboard, brightnessctl, pamixer, gvfs, udiskie automount, power-profiles-daemon, sof-firmware, bolt, ddcutil | `config.json` + `post-install.sh` |
| Fonts | Fira Code Nerd Font (default monospace, Ghostty), Noto (incl. CJK), Font Awesome, Yaru icons | `config.json` + `post-install.sh` |
| CLI | bat eza fd fzf ripgrep zoxide starship btop fastfetch lazygit jq tmux tldr neovim mise yay plocate; starship/zoxide/mise set up in `/etc/bash.bashrc` | `config.json` + `post-install.sh` |
| Login screen | greetd + `noctalia-greeter`, one "Hyprland" session (uwsm, started quietly by `qyk-hyprland-session`; stock session entries skipped via `NoExtract`) | `config.json` + `post-install.sh` |
| Locale | `en_US.UTF-8`, `us` keyboard, `America/Chicago`, NTP | `config.json` |
| Mirrors | Omarchy stable mirror only: a delayed snapshot of the official repos, with Arch-signed packages | `config.json` + `post-install.sh` |
| Extra repo | `[omarchy]`, added after the official repos, for prebuilt packages (browsers, …) | `post-install.sh` |
| Services | NetworkManager, PipeWire, Bluetooth, CUPS, ufw (enabled) | `config.json` |
| Fonts | noto-fonts, noto-fonts-emoji, ttf-liberation, ttf-dejavu | `config.json` |
| pacman | `Color`, 5 parallel downloads | `config.json` |
| Snapshots | Snapper on `/` only, no timeline, number cleanup (10 + 5 important) | `post-install.sh` |
| Snapshot on update | `snap-pac` (pre/post on every pacman transaction) | `post-install.sh` |
| Bootable snapshots | `limine-mkinitcpio-hook`, `limine-snapper-sync`, `btrfs-overlayfs` hook | `post-install.sh` (from `[omarchy]`) |
| Boot splash | Plymouth with a minimal `qyksys` theme; draws the LUKS passphrase prompt (`PLYMOUTH=no` to skip) | `post-install.sh` |
| Kernel safety | `kernel-modules-hook` | `post-install.sh` |

## Files

- `config.json`: the archinstall config. Edit the hostname and anything else here.
- `install.sh`: runs on the ISO. If its other files aren't next to it, it downloads them from GitHub. It adds the disk layout for the disk you pick and embeds `post-install.sh` as an archinstall `custom_commands` entry, then starts archinstall.
- `test-vm.sh`: a UEFI libvirt test VM that boots the Arch ISO (see [Testing in a VM](#testing-in-a-vm)).
- `post-install.sh`: runs inside the new system (archinstall runs it via arch-chroot) and sets up the snapshot and Limine stack. install.sh copies it, with its data files, to `/root/qyksys/` on the new system; re-run it later with `sudo bash /root/qyksys/post-install.sh`.
- `noctalia-templates.toml`, `noctalia-hyprland-colors.lua`: Noctalia theme templates (each user gets the `.toml` as `~/.config/noctalia/qyksys.toml`).
- `hypr-defaults.lua`: the shared Hyprland config, installed to `/usr/local/share/qyksys/hypr/defaults.lua`. Each user's `~/.config/hypr/hyprland.lua` loads it and then adds their own settings.

## Check the config without installing

```sh
sudo pacman -S archinstall                    # once, on any Arch machine
sudo ./install.sh --dry-run /dev/nvme0n1      # parses + validates, then stops
```

`--dry-run` loads the config, opens the menu so you can inspect each section, and runs archinstall's bootloader and layout checks. It returns before any disk is touched. The disk you pass only has to exist.

## Install

Boot the Arch ISO in **UEFI** mode, get online (`iwctl` for Wi-Fi), then run:

```sh
bash <(curl -fsSL https://raw.githubusercontent.com/scottmonster/qyksys/master/arch/install.sh)
```

The script then:

1. Downloads `config.json`, `post-install.sh` and `hypr-defaults.lua` to `/root/qyksys-arch/`.
2. Updates archinstall on the live system if the ISO's copy is older than 4.5.
3. Asks which disk to use (or takes the only one), then asks you to type its path again to confirm.
4. Asks for the LUKS passphrase.
5. Opens archinstall's menu with everything filled in. Set the root password and your user, then choose **Install**.

Options go after the command, for example `bash <(curl -fsSL …/install.sh) --no-encrypt /dev/vda`. To change the hostname or anything else, edit `/root/qyksys-arch/config.json` and run `/root/qyksys-arch/install.sh`. From a checkout of this repo, `./install.sh [options] [/dev/DISK]` uses the local files instead. To install from another branch or a fork, set `QYKSYS_RAW` to the raw URL of its `arch/` directory.

Before rebooting, check that `/mnt/var/log/qyksys-post-install.log` ends with `==> Done`.

If the post-install step fails before the boot config is switched over, archinstall's own Limine entries stay in place, so the system still boots. Fix the problem and re-run the script.

## Logs

- `/root/qyksys-logs/` on the ISO: `install.log` (this script), plus copies of archinstall's logs and the post-install log, gathered when `install.sh` exits, even if it failed.
- `/var/log/qyksys-post-install.log` on the new system (`/mnt/var/log/…` before rebooting).

## Testing in a VM

`test-vm.sh` manages a libvirt VM (`qyksys-arch-test`: UEFI, Secure Boot off, 8 GB RAM, 40 GB disk at `/dev/vda`):

```sh
./test-vm.sh reset          # fresh VM booting the newest ~/Downloads/archlinux-*.iso
./test-vm.sh view           # open its screen
./test-vm.sh serve          # serve this folder to the VM and type the install command into it
./test-vm.sh type 'TEXT'    # type TEXT + Enter into the VM's console
./test-vm.sh logs           # copy all install logs out of the VM to ./vm-logs/
./test-vm.sh exec 'CMD'     # run a command in the VM
./test-vm.sh delete
```

`serve` lets the VM install from your working copy, so you can test edits without pushing. It types `curl -s 192.168.122.1:8000/i | bash` into the VM for you (`--no-type` only prints it). `i` is a small wrapper that runs `install.sh` with `QYKSYS_RAW` pointing back at the server. `logs` and `exec` go through the QEMU guest agent: the ISO runs it, and `post-install.sh` installs it on the new system when it detects a VM.

## Omarchy's mirror and repo, without Omarchy

This uses two pieces of Omarchy's package setup and nothing else. None of Omarchy's desktop, configs or `omarchy` packages get installed.

**Mirror: `stable-mirror.omarchy.org`.** This is the only Arch mirror, used for the install itself (`custom_servers` in `config.json`) and afterwards (`post-install.sh` writes `/etc/pacman.d/mirrorlist`).
- It's a snapshot of `core`, `extra` and `multilib` that runs about a month behind Arch. On 2026-11-23 it was serving the 2026-10-21 snapshot.
- The packages are Arch's own and are checked against Arch's keys. So the mirror controls *when* you get updates, but it can't change *what* you get.
- The original mirrorlist is saved as `/etc/pacman.d/mirrorlist.qyksys-orig`. To go back to current Arch, set `USE_OMARCHY_MIRROR=no`, or restore that file and run `pacman -Syyu`.
- Current Arch mirrors aren't added as a fallback on purpose. Mixing them in would defeat the delay.

**Repo: `[omarchy]` at `pkgs.omarchy.org/stable`.** This is Omarchy's own build of about 280 packages, signed with Omarchy's key `40DFB630…`. It's added at the *end* of `pacman.conf`, so where a name exists in both, Arch's package wins (today that's `ghostty*`, `quickshell` and `yt-dlp`). It's kept enabled, so its packages update with `pacman -Syu`.
- It provides the two Limine helpers prebuilt, so nothing gets compiled during install.
- It also provides prebuilt copies of things you'd otherwise build from AUR, such as `brave-origin-bin` and `google-chrome`. Install them with `pacman -S`, or list them in `OMARCHY_EXTRA_PACKAGES` in `post-install.sh`. Nothing from it is installed unless you ask. Omarchy's kernels (`linux-omarchy*`) aren't used; the kernels are Arch's `linux` and `linux-lts`.
- Its versions lag the AUR. On 2026-11-23 the Limine helpers were 1.40.0 / 1.32.1, against 1.41.0 / 1.33.0 on AUR.

**Other sources for the Limine helpers** (`PACKAGE_SOURCE` in `post-install.sh`):

| `PACKAGE_SOURCE` | What happens | Updates |
|---|---|---|
| `omarchy` (default) | Installs both from `[omarchy]` | `pacman -Syu` |
| `chaotic-once` | Enables Chaotic-AUR, installs both, then removes the repo and its keys again | `sudo qyk-limine-helpers update` |
| `chaotic` | Same, but `[chaotic-aur]` stays enabled | `pacman -Syu` |
| `aur` | Builds both from source (GraalVM ~350 MB + gradle + JDK, removed afterwards) | Rebuild yourself |

## Boot splash and passphrase prompt

Plymouth draws the boot splash and the LUKS passphrase prompt. The default `qyksys` theme is text only: a dark background, a title, and the prompt with `*` for each character typed (`/usr/share/plymouth/themes/qyksys/`).

Animated Arch-logo themes of our own are committed already built in `plymouth-gallery/arch/`. The install copies the one set as `PLYMOUTH_THEME`, and `sudo qyk-plymouth-theme install arch-...` copies others from the repo (`qyk-plymouth-theme available` lists them). Nothing is generated at install time unless a theme isn't in the repo yet. The strongest are in `plymouth-themes/`: `arch-h-lock` and `arch-h-gimbal` (film-style HUDs locking onto the logo), `arch-k-chevron` and `arch-k-compass` (choreographed bold strokes), `arch-o-relief` and `arch-o-contour` (op-art: a waveform mountain range and a topographic map of the logo), and `arch-w-monolith` and `arch-w-strata` (3D: an extruded slab orbiting over a grid floor, and stacked plates twisting into a spiral). Fifteen earlier ones (`arch-splash`, `arch-shards`, ...) are in `make-arch-plymouth-themes.py`, which generates them all; any `plymouth-themes/*.py` file with a `THEMES` dict is picked up automatically. To work on one, render it with a contact sheet: `python3 plymouth-themes/run.py plymouth-themes/hud.py /tmp/out`.

To browse them all, open `plymouth-gallery/index.html` in a browser. The Arch-logo themes are committed in `plymouth-gallery/arch/`, so a fresh clone shows those. The 80 adi1090x themes go in `plymouth-gallery/collection/`, which is gitignored. Run `./qyk-plymouth-gallery` to download them (once, about 540 MB) and to regenerate the page after changing a theme (`--regen` re-renders the Arch-logo themes). On an installed system the same command builds the gallery in `~/.cache/qyksys/plymouth-gallery`.

`qyk-plymouth-theme` manages themes, including the 80 animated ones in [adi1090x/plymouth-themes](https://github.com/adi1090x/plymouth-themes) (GPL-3.0). It downloads only the themes you pick:

```sh
qyk-plymouth-theme available             # names in the collection
sudo qyk-plymouth-theme install circle   # download one or more
sudo qyk-plymouth-theme preview circle   # show it now, no reboot
sudo qyk-plymouth-theme set arch-h-lock  # use it at boot (rebuilds boot images)
qyk-plymouth-theme list                  # installed themes, * = current
```

`preview` switches to a spare console, plays the splash for a few seconds (`preview NAME SECONDS`), then shows the passphrase prompt. Type anything and press Enter to return to your desktop; Ctrl+Alt+F1 also works. To get themes during the install, list them in `PLYMOUTH_EXTRA_THEMES` (and pick one with `PLYMOUTH_THEME`) in `post-install.sh`. Press Esc during boot to see the text log behind the splash.

## Day to day

- `sudo pacman -Syu` takes a pre/post snapshot pair. Only the **pre** snapshot is added to the boot menu.
- `snapper list` and `limine-snapper-list` show your snapshots. After editing `/etc/default/limine`, run `sudo limine-update`.

## Rolling back

1. Reboot. In Limine, open **Snapshots** and pick the one from before the bad update.
2. The snapshot boots read-only, with an overlay on top. Check that things work.
3. Run `sudo limine-snapper-restore`, then reboot.

## Notes

- **Why archinstall's UKI option is off:** archinstall's UKI setting rewrites the mkinitcpio presets to build `EFI/Linux/arch-*.efi`, while limine-entry-tool builds its own UKIs. Having both on would put two sets on the ESP. So UKIs come from limine-entry-tool (`ENABLE_UKI=yes` in `/etc/default/limine`).
- **ESP size:** two kernels, NVIDIA modules, UKIs and per-snapshot kernel copies fill 4 GiB fast. `limine-snapper-sync` drops the oldest snapshot entries once the ESP is 85% full. Use `--esp-size 8` if you want more bootable snapshots.
- **Two kernels → DKMS:** because `linux-lts` is selected, archinstall uses `nvidia-open-dkms` plus headers rather than the prebuilt `nvidia-open`.
- **Leftover archinstall files:** archinstall's Limine binary in `EFI/arch-limine/` and its NVRAM entry stay in place. Its config file is removed, so both boot entries read the same `/boot/limine.conf`.
- Test the whole flow (install, update, boot a snapshot, restore) in a UEFI VM first.
