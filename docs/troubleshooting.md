# Troubleshooting

## Permissions

On a typical desktop, access to the scanner works out of the box, with no
group membership needed. systemd-logind grants the locally logged-in user an ACL
on the USB device node:

```console
$ getfacl /dev/bus/usb/001/022 | grep $USER
user:you:rw-
```

If a scan ever fails with **"No permission to use the scanner"** (SANE
`ACCESS_DENIED`, exit 11), check that ACL. It applies to a local graphical
session, so it will be missing over plain SSH. The `sane` package also grants
the `saned` group access via `/usr/lib/udev/rules.d/66-saned.rules`, so the
fallback is `sudo gpasswd -a $USER saned`, then log out and back in.

### AppImage and Flatpak without a system SANE

The AppImage and the Flatpak bring their own SANE, but **the USB permission
comes from your system**. The logind ACL is only granted to devices that
SANE's own udev rules have marked as scanners, so on a system without the
`sane` (or `sane-backends`) package nobody gets access.

Either install that package, or add this rule for just the P-208II:

```sh
echo 'SUBSYSTEM=="usb", ATTRS{idVendor}=="1083", ATTRS{idProduct}=="165f", TAG+="uaccess"' \
    | sudo tee /etc/udev/rules.d/70-canon-p208ii.rules
sudo udevadm control --reload && sudo udevadm trigger
```

Then unplug the scanner and plug it in again.

The Flatpak also needs `--device=all` for USB access, which its manifest
already grants.

## Error messages

`scanimage` exits with the raw SANE status code. Sheaf maps each one to a plain
message instead of a traceback.

| Exit | SANE status | Shown as |
|---|---|---|
| 0 | GOOD | Scanned N pages |
| 1 | (open failed) | Could not open the scanner. Sheaf resets it and retries automatically |
| 2 | CANCELLED | Scan cancelled |
| 3 | DEVICE_BUSY | Scanner is busy: another application is holding it |
| 4 | INVAL | The scanner rejected a setting |
| 5 | EOF | Scan finished |
| 6 | JAMMED | Paper jam: clear the feeder |
| 7 | NO_DOCS | Feeder is empty (**or** the normal end of a batch, see below) |
| 8 | COVER_OPEN | Cover is open |
| 9 | IO_ERROR | Communication failed: check the USB cable |
| 10 | NO_MEM | Out of memory: try a lower resolution |
| 11 | ACCESS_DENIED | No permission to use the scanner |

A `--batch` run ends when the feeder runs out. Measured on real paper, that is
exit **0** if at least one page was produced, and exit **7** only if none was.
So exit 7 means you forgot to load paper. (Exit 7 *with* pages is treated as
success too, to be safe.)

Sheaf also handles these as normal states rather than crashes:

- the scanner being absent at launch
- the scanner being unplugged mid-scan
- `scanimage` missing from `PATH`

## If the scanner "disappears"

Killing `scanimage` mid-scan leaves the P-208II visible in `lsusb` but
unopenable. `scanimage -L` stops listing it, and it does not recover on its own.

Sheaf avoids causing this. Cancel gives `scanimage` 20 seconds after `SIGTERM`,
because the driver only shuts down after the page in flight finishes. When it
happens anyway, Sheaf recovers by resetting the scanner's USB port, the software
equivalent of replugging it, which needs no root. That runs automatically after
a failed open, or after a cancel that had to be forced. It is also available
manually as **☰ → Reset scanner**.

The same recovery covers a device string that went stale because the scanner
was replugged and came back at a different USB address.
