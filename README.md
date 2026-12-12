# HP Reverb G2 on Linux

What worked and what did not, measured on one machine, with the log lines that show it.

**Machine:** Debian 13, KDE Plasma 6.3, NVIDIA TITAN Xp (Pascal) on the closed 580.178.04
driver, SteamVR with the Oasis driver (Steam app 3824490), December 2026.

Setup steps (udev rules, controller pairing) are in the community guides:
[vronlinux.org WMR page](https://vronlinux.org/docs/hardware/wmr/) and the
[Oasis wiki](https://github.com/mbucchia/Oasis-Driver-for-Windows-Mixed-Reality/wiki).
Where this file disagrees with them, it says so.

## SteamVR + Oasis

**Works under KDE Wayland.** KWin leases the headset display: `Acquired drm display!`,
`Headset is using direct mode` in `vrcompositor.txt`. Headset and controllers are tracked,
and the runtime's controller models load.

**90 Hz without driver patches.** SteamVR offers 4320x2160 at 90 and 60 Hz and recommends 90;
an OpenXR app measured 90 headset fps. The guides say NVIDIA holds the G2 to 60 Hz unless the
*open* kernel modules are patched. That patch cannot apply to Pascal, and the closed 580
driver did not need it.

**SteamVR 2.18.4 (public) works.** vronlinux.org says Oasis needs the SteamVR beta; it did not.

**SteamVR 2.19.6 (beta) is unstable.** In three hours, `coredumpctl` recorded 12 crashes of
Steam's web helper, 2 of `vrcompositor` and 2 of `vrserver` (one mid-game). While the web
helper was in a bad state, Steam's library did not appear in VR and the SteamVR volume slider
did nothing.

**X11 does not work on NVIDIA** (tested with 2.19.6 only). SteamVR finds no headset display:
`Looking for direct display through RandR: (nil)`, `... through Vulkan WSI: (nil)`,
`VRInitError_Compositor_CannotDRMLeaseDisplay`. The driver treats the G2 (`DP-4`) as a desktop
monitor; `xrandr --output DP-4 --off` and `--set non-desktop 1` do not change that. The Oasis
wiki recommends X11 and blames Wayland failures on Mesa; its NVIDIA + X11 test was a Samsung
Odyssey+, not a G2.

**No async reprojection on NVIDIA.** SteamVR turns it off (`Async: Automatically disabled as
default based on the detected Vulkan environment`). An app below the display rate judders;
one far above it takes GPU time the compositor needs.

## Writing an OpenXR app for it (SteamVR, NVIDIA)

Found while building an in-game OpenXR plugin (Besiege VR) against SteamVR 2.18 on the closed
NVIDIA driver.

**Projection layers are not reprojected.** A projection layer is shown at the current head pose
whatever pose it was submitted with: eyes frozen on purpose moved with the head. Predicting the
pose further ahead did not help. An app that cannot hold the display rate gets no rotational
correction from it.

**Quad layers are placed every display frame.** A quad layer in LOCAL space is drawn where it
is from the current head pose, so a quad filling the frustum the frame was rendered with gives
rotation-only reprojection for free. Head translation between render and display is not
corrected: with a frame shown twice, the world jumps when the head moves.

**16 layers a frame.** `maxLayerCount` is 16 (Monado too). Past it the lowest layers are dropped.

**Swapchains are capped too.** SteamVR 2.19 refuses `xrCreateSwapchain` with
`XR_ERROR_LIMIT_REACHED` past some count (Monado did not). An app that makes a swapchain per
short-lived layer must destroy unused ones as soon as it needs a new one, not on a timer.

**Quads are drawn from the front only.** Seen from behind, a quad layer is invisible (Monado
too); turn it round to show a back.

**Render models report every part hidden.** With `XR_EXT_render_model`, SteamVR reported all
seven parts of the G2 controller model invisible in some scenes; following that visibility
hid the whole model.

**The menu button may not reach an OpenXR app through Oasis.** An app's suggested binding for
`/interaction_profiles/hp/mixed_reality_controller` `.../input/menu/click` comes out in SteamVR's
generated binding file (`~/.local/share/Steam/config/openxr/steam.app.<appid>_hpmotioncontroller_*_binding.json`)
as `/user/hand/*/input/menu`, but the Oasis driver's controller profile
(`Oasis Driver for Windows Mixed Reality/resources/input/mixedreality_hpcontroller_profile.json`) names
that button `/input/application_menu`. The action bound to it never fired in Besiege VR (the game side
was checked separately), and SteamVR's binding screen offered no "menu" to bind. Editing the generated
file so both paths read `/user/hand/*/input/application_menu` is the fix tried (back the file up first;
SteamVR reads it when the app starts, and writes a new numbered file when the app's suggestions change).
Once a binding has been saved for the app, SteamVR uses that instead: `steamvr.vrsettings` names it
(`steam.app.<appid>` → `hpmotioncontroller_250820_CurrentURL_openxr`, a `vr-input-workshop://<id>`
autosave) and its file is `~/.local/share/Steam/steamapps/workshop/content/250820/<id>/*_legacy.bin`
(JSON). An edit there works, but only on this machine: the autosave lives in the Steam Workshop, and
reinstalling SteamVR downloaded it again over the edit. To keep the fix, save it from SteamVR's own
binding screen (bind the menu button to the action there and save the personal binding), which
uploads it to that autosave.

## Setup traps

**OpenXR default runtime.** If the system default is Monado, Proton games start Monado, which
crashes because SteamVR holds the headset (`LIBUSB_ERROR_BUSY`), and the game reports no
headset. Make SteamVR the user default:

```sh
mkdir -p ~/.config/openxr/1
ln -s ~/.local/share/Steam/steamapps/common/SteamVR/steamxr_linux64.json ~/.config/openxr/1/active_runtime.json
ln -s ~/.local/share/Steam/steamapps/common/SteamVR/steamxr_linux32.json ~/.config/openxr/1/active_runtime.i686.json
```

**"SteamVR isn't set as the default OpenXR runtime" keeps coming back.** A false alarm.
SteamVR runs in Steam's container (pressure-vessel), which mounts an empty tmpfs over
`~/.config/openxr/1`; the prompt and its button only see that. Games still get SteamVR.

**SteamVR restarts in a loop and ignores Launch.** With SteamVR as the default and unable to
start fully, Steam's Proton driver check (`d3ddriverquery64.exe`) starts `vrserver` through
wineopenxr. It waits for a status window that never comes and quits after about 30 s, and
Steam repeats the check. While that server runs, Steam ignores a SteamVR launch: stop
`vrserver` and launch straight after.

**Quiet headset audio.** The speakers are a generic "USB Audio" device (Realtek `0bda:4c15`
behind the headset's hub). Its system volume started at 40% (−24 dB); set it in the desktop
mixer.

**No panel brightness control.** The G2 exposes no backlight setting to any runtime. SteamVR's
brightness slider dims only its own environment, not the panels. Monado has a device brightness
API (`monado-ctl`, libmonado `mnd_root_set_device_brightness`), but its WMR driver does not
implement it: the only display command it sends is screen on/off (HID report `0x04`).
Monado's driver sends no backlight command, and none is known; on Windows, WMR offers none either. What remains is the
picture itself: SteamVR's colour gain (`hmdDisplayColorGainR/G/B` in `steamvr.vrsettings`,
or OVR Advanced Settings' colour controls), which scales the rendered image in the compositor.
Below 1.0 it darkens; above 1.0 it brightens mid-tones but clips highlights, and the
backlight stays as it is. Oasis's own Brightness setting (SteamVR Settings, Windows Mixed
Reality) is the same kind of thing: its wiki calls it "software gamma correction". The
headset's HID descriptors declare no brightness report either; the only display controls
are screen on/off and two fixed 60/90 Hz mode records ([`usb/PROTOCOL.md`](usb/PROTOCOL.md)).

## Monado

**Debian's Monado 25.0.0.** It finds the G2 but fails to create it (`Failed to create WMR HMD
device`): SLAM tracking wants `libbasalt.so`, which Debian does not ship. With SLAM off it
drives the display (leased from KWin, 90 fps) with rotation-only tracking, and finds no
controllers (`Failed to request controller status from HMD`).

```sh
systemctl --user set-environment WMR_SLAM=FALSE WMR_HANDTRACKING=FALSE
systemctl --user reset-failed monado.service
```

**From source, for positional tracking.** [`monado/`](monado/) has a script that runs a
self-built Monado in place of Debian's socket-activated service. It also has two patches that
make Monado wait up to 3 s for the controllers when the first status request fails; the
first also logs failed controller writes. Built
here, all `RelWithDebInfo` with `XRT_FEATURE_SLAM=ON`:

| Prefix | Source |
| --- | --- |
| `prefix` | [Monado](https://gitlab.freedesktop.org/monado/monado) `main` + [mateosss/basalt](https://gitlab.freedesktop.org/mateosss/basalt), patch `wmr-wait-for-controllers.patch` |
| `prefix-constellation` | [thaytan/monado](https://gitlab.freedesktop.org/thaytan/monado) `dev-constellation-controller-tracking` (controller tracking), patch `wmr-wait-for-controllers-constellation.patch` |

How well either tracks the G2 and its controllers has not been recorded yet. vronlinux.org
calls the constellation branch's controller tracking "very rough".

## Diagnostics

- SteamVR's frame counts for the running app (presented, dropped, timed out):
  `LD_LIBRARY_PATH=$D $D/vrcmd --stats`, with `D=~/.local/share/Steam/steamapps/common/SteamVR/bin/linux64`.
- Logs: `~/.local/share/Steam/logs/` (`vrcompositor.txt`, `vrserver.txt`, and
  `xrclient_<app>.txt` for each OpenXR app). Crashes: `coredumpctl list`.
- Which OpenXR runtime a program gets: `XR_LOADER_DEBUG=info`.
- What the headset itself reports (HID descriptors, version and mode records, config block,
  IMU temperatures, firmware debug text): read-only scripts and findings in
  [`usb/`](usb/PROTOCOL.md).
