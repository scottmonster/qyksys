Omarchy uses essentially the same stack I recommended for vanilla Arch.
Component	Omarchy uses
Filesystem	Btrfs
Disk encryption	LUKS2
Bootloader	Limine
Snapshot management	Snapper
Bootable snapshot integration	limine-snapper-sync
Kernel and initramfs management	limine-mkinitcpio-hook
Boot images	Unified Kernel Images (UKI)
Automatic snapshots	Custom Omarchy update scripts
Snapshot retention	Last five system snapshots, introduced in v3.6.0
Rollback	Manual selection through Limine
Automatic configuration during installation	Yes


GitHub+3
How Omarchy handles updates
Unlike snap-pac, Omarchy uses its own update script to trigger snapshots.
1. Run omarchy update.
2. Check available disk space.
3. Create a pre-update Btrfs snapshot using Snapper.
4. Update system packages.
5. Synchronize bootable snapshots with Limine.
6. Automatically clean up older snapshots.
Scheduled timeline snapshots are disabled. Only the root filesystem is snapshotted by default, leaving /home unaffected during rollback. 
GitHub+2

Relevant Omarchy source code
You could use Omarchy's existing configuration as a reference for your vanilla Arch installation:
- Snapper installation script
- Snapper configuration
- Limine configuration
- Snapshot management script
- Update process documentation
You do not need Omarchy to replicate this functionality. You could reproduce its snapshot and recovery infrastructure on vanilla Arch with Hyprland and Noctalia, replacing Omarchy's custom update script with snap-pac to automatically capture snapshots during ordinary pacman transactions.

















can we use an archinstall config to do this?












Yes. We can use a standard archinstall JSON configuration with post-installation commands to reproduce Omarchy's snapshot and rollback infrastructure without installing Omarchy itself.

The goal would be to run a single command from the Arch ISO:
archinstall --config config.json


Everything would be configured before the first reboot.
What the configuration would handle
Feature	Native Archinstall	Post-install commands
Btrfs filesystem	Yes	
Btrfs compression	Yes	
Btrfs subvolumes	Yes	
4 GiB EFI partition	Yes	
LUKS encryption (optional)	Yes	
Limine bootloader	Yes	
Snapper	Yes	
Automatic update snapshots	Yes, via snap-pac	
limine-snapper-sync		Yes
limine-mkinitcpio-hook		Yes
Bootable snapshots		Yes
Kernel preservation		Yes
Snapshot retention policy		Yes
Manual system rollback		Yes

Archinstall explicitly supports a custom_commands configuration property and executes those commands inside the installed system after configuring Btrfs snapshots. 
GitHub+1


The Limine integration requires additional AUR packages and configuration. 
GitLab+1

Recommended approach
I would maintain two files in a small Git repository:
arch-setup/
├── config.json
└── post-install.sh


- config.json: Standard Archinstall configuration.
- post-install.sh: Installs and configures the remaining snapshot infrastructure.
You could still use the interactive Archinstall menu to select your disk, username, passwords and desktop environment before proceeding.

This would give you the same essential recovery capabilities as Omarchy while retaining vanilla Arch, without adopting Omarchy's repositories, desktop configuration or custom update mechanism.

Ordinary pacman -Syu commands would automatically create snapshots, and previous system states would be available directly from the Limine boot menu.

I would test the complete configuration and an actual rollback in a virtual machine before using it on your primary computer.

----


