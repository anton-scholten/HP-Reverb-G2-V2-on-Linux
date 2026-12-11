# What the G2 says over USB

The headset's USB devices, every HID report their descriptors declare, what was read back
from one G2 (Rev B, built July 2022) with read-only requests, and what Monado does with each.
"Monado" means `src/xrt/drivers/wmr/` at commit `1b8f8c5` (December 2026); OpenHMD's
`src/drv_wmr/` reads the same config and IMU packets and nothing more.

Serial numbers and other per-unit strings read from the headset are left out below.

## Devices

| VID:PID | Name | Interfaces |
|---|---|---|
| `04b4:6504` | HP Windows Mixed Reality (Cypress hub, USB 3.1) | hub |
| `03f0:0580` | Quanta "QHMD A85V": HP's **control** device | HID, interrupt 64-byte in and out |
| `045e:0659` | Microsoft **HoloLens Sensors** | 2: HID (IMU, config, controllers), 3: bulk EP 5 (cameras), 4: bulk EP 6 (unused by Monado) |
| `0bda:4c15` | Realtek "Generic USB Audio" | audio; HID volume and telephony keys (reports 3, 5) |

The control device talks to the panels; the sensors device carries everything tracking needs.

## Control device (`03f0:0580`)

The descriptor marks almost every field constant, including the ones that carry data. Report
IDs, sizes, usages and what is known of each:

| ID | Kind | Bytes | Usage | Content |
|---|---|---|---|---|
| `0x01` | in | 3 (sends 4) | sensor `04b1`, VR `0022` | Proximity and IPD (0-4095 for 60.000-68.000 mm), sent on each proximity change. The G2 sends one byte more than declared; see "Control device input" below. Monado's decoder expects the G1 layout and drops it. |
| `0x02` | in | 3 | sensor `04b2`/`04b5`/`04b6` | Unknown. On the G1 it follows a proximity event, always `02 XX 0d 26` (Monado comment). |
| `0x03` | feature, const | 8 | vendor `fffd:0007` | Read: `01 01 03 00 00 00 00 00`. Probably a version (1.1.3). Unused by Monado. |
| `0x04` | feature | 1 | VR `0021` Display Enable | **Screen on/off**: Monado sets `04 01` / `04 00`. The only display control the device declares. |
| `0x05` | in | 32 | vendor `fffd:0001`-`001d` | Device status, sent three times while the screen powers up and never again; the last one carries values. Monado expects 11 bytes (G1) and decodes only two "display ready" flags. See "Control device input" below. |
| `0x06` | feature | 1 | vendor `fffd:0008` | Writable, unknown. Monado reads it once at start (`data_3`). Not written by anyone. |
| `0x07` | out | 1 | LED page `0028` | Unknown; nothing sends it. |
| `0x08` | feature, const | 62 | vendor `fffd:000a`/`000b` | A 32-character hex ID string, then `DPSH`. Monado reads and logs it at start (`data_2`). |
| `0x09` | feature, const | 62 | vendor `fffd:000c`/`000d` | The HP serial number, then `PSH`. Monado reads it at start (`data_1`). |
| `0x0a` | feature, const | 36 | VR `003b` | 16-bit 0, then the HP serial number again. |
| `0x0b` | feature, const | 37 | VR `003b` | 16-bit 0, then `8`. |
| `0x0c` | feature, const | 12 | VR `003b` | 16-bit 0, then 10 binary bytes. |
| `0x0d` | feature, const | 16 | VR `003b` | 16-bit 0, then a 14-character board or panel serial. |
| `0x0e` | out | 63 | VR `003b` | Unknown; nothing sends it. |
| `0x11` | feature, const | 63 | vendor `fffd:0020` | **90 Hz display mode**: `90001 / 1000` (Hz) twice, then `15933000` twice. |
| `0x12` | feature, const | 63 | vendor `fffd:0021` | **60 Hz display mode**: `60000 / 1000` twice, then `23350000` twice. |
| `0x50` | feature + out | 63 | vendor `fffd:0050`/`0051` | Wake-up handshake: Monado sends `50 01` and reads `0x50` back, four times, before the screen enable. |

`0x11` and `0x12` are the two modes SteamVR offers (4320x2160 at 90 and 60 Hz). The two values
per mode are left and right panel. The large number does not scale with the frame period
(15.9 M at 90 Hz, 23.4 M at 60 Hz; ratio 1.47, not 1.5), so it is not a plain period in ns;
a pixel-clock or backlight timing is possible, not shown.

No report declares brightness, backlight level or persistence. The writable ones are `0x04`
(screen), `0x06` (one unknown byte), `0x07`, `0x0e` and `0x50`; of those, Monado sends only
`0x04` and `0x50`.

## HoloLens Sensors (`045e:0659`, HID interface)

| ID | Kind | Bytes | Content |
|---|---|---|---|
| `0x01` | in | 380 | IMU: 4 x u16 temperature, 4 x u64 gyro timestamp, gyro 3 x 32 x i16, 4 x u64 accel timestamp, accel 3 x 4 x i32, 4 x u64 video (camera frame) timestamp. Four samples a packet, about 230 packets a second. |
| `0x02` | in 32 / out 63 | | Command channel: out `02 <cmd>`, replies come back as in `0x02`. |
| `0x03` | in | 508 | Firmware debug text: `Dlo+` magic, u32 timestamp (ms), u16 sequence, u8 source, text. Monado logs it at debug level; OpenHMD drops it. |
| `0x04` / `0x05` | out / in | 255 | Undocumented. |
| `0x06`, `0x0e` | in | 44 | Controller data tunnelled over the headset's Bluetooth radio (left, right). |
| `0x07`, `0x0b`, `0x0f`, `0x13` | in 77 / out 63 | | Undocumented; probably controller command channels. |
| `0x08`-`0x15` | various | | Undocumented feature reports, some with 32-bit fixed-point fields (`0x0c`, `0x14`: 14 values, exponents 10 and 8: plausibly per-controller calibration). |
| `0x16` | in / out / feature | 63 | Bluetooth control (pairing, online status): `WMR_MS_HOLOLENS_MSG_BT_CONTROL`. |
| `0x17` | in | 6 | Controller status: controller id, state (0 unpaired, 1 offline, 2 online), VID, PID. Idle G2: `17 0X 01 5e 04 6a 06` (`045e:066a`, G2 controller, offline). Sent about 4 times a second, even with no runtime. |
| `0x18` | feature | 8 | Undocumented. |

Commands on report `0x02` (all from Monado and OpenHMD):

- `02 07`: start the IMU stream (report `0x01`). The firmware answers on `0x03` with
  `RequestImuEnable forSpi=0`.
- `02 0b`, `02 <part>`, then `02 08` repeated: read a config part, 30 bytes per reply
  (reply byte 1: 1 = more, 2 = done; byte 2 = length). Part `0x06` is 84 bytes of metadata
  whose first two bytes are the size of part `0x04`; part `0x04` is the config itself.

**IMU temperature.** The four u16 values read 5460-5490 on a headset idle at room temperature
(controllers off, screen off). Neither Monado nor OpenHMD scales or uses them. At 0.01 °C a
unit they would be 54.6-54.9 °C, high for an idle headset; as ICM-20602 raw counts
(raw / 326.8 + 25) they would be 41.8 °C. The factory calibration recorded IMU temperatures
of 31-35 °C. Unknown which, if either.

## Config block

12,475 bytes: a 653-byte header, then JSON XOR-obfuscated with a fixed key (`wmr_config_key.h`
in Monado, worked out by pH5's `wmr-config`). The header holds manufacturer (`HP Inc.`),
device (`VR3000-0XX`), serial, UID, name (`HP Reverb Virtual Reality Headset G2`), revision
(`RevB.M.S`) and revision date.

The JSON (`CalibrationInformation`) holds:

- `Displays[2]`: per eye `DisplayWidth` 4320 / `DisplayHeight` 2160 (the shared framebuffer),
  `Affine` (pinhole: f about 1470 px, centre about (1166, 1087)), a 3-coefficient radial
  polynomial per colour (`DistortionRed/Green/Blue`, model `Polynomial3K`, chromatic
  aberration correction), `VisibleAreaCenter` / `VisibleAreaRadius` (1500 px), and the
  panel-to-IMU pose `Rt`. Monado uses all of these.
- `Cameras[4]`: 640x480 tracking cameras, `Rational6KT` lens model, poses.
- `InertialSensors[3]`: ICM-20602 gyro and accelerometer, plus magnetometer: mixing matrix,
  bias with a temperature model, noise.
- `Metadata`: serial, factory calibration date, `HardwareConfiguration` `EV1`, calibration
  format 1.4, `DeviceName` `Quanta`.
- `NamedParameters`, `TemperatureData`: duplicate distortion parameters, IMU temperatures
  during calibration.

Nothing in it describes the panel model, the backlight or a brightness range.

## Cameras (bulk endpoint 5)

Not probed here. Monado sends a 12-byte command (`Dlo+` magic, length, then `0x81` cameras on
or `0x82` off) and an 18-byte exposure/gain command (`0x80`, camera id, exposure 60-9000,
gain 16-255).
Frames come back on the same endpoint, each tagged `Dlo+`.

## Reading it yourself

Everything here came from these, none of which sends SET_FEATURE:

```sh
python3 -I usb/hid-descriptor.py /sys/class/hidraw/hidrawN/device/report_descriptor
python3 -I usb/hid-listen.py /dev/hidrawN 10
python3 -I usb/g2-query.py control /dev/hidrawN          # GET_FEATURE on the constant reports
python3 -I usb/g2-query.py config /dev/hidrawN OUTDIR path/to/monado/src/xrt/drivers/wmr/wmr_config_key.h
```

`grep HID_NAME /sys/class/hidraw/hidraw*/device/uevent` says which node is which. `config`
writes the raw block, the header and the de-obfuscated JSON to `OUTDIR`; both contain the
serial number. The IMU stream needs `02 07` sent on the sensors device first.

## Control device input, captured

60 s on the control device under SteamVR + Oasis with the screen on, the headset put on and
taken off a few times. Only report `0x01` arrived, once per proximity change and never
otherwise:

```
01 01 00 4a 0d    proximity 0 (off the head), IPD 0x0d4a = 3402
01 01 01 35 0d    proximity 1 (on the head),  IPD 3381
```

The packet is 5 bytes, one more than the descriptor declares: report ID, a constant `01`,
the proximity flag, then the IPD (16-bit little-endian). With the descriptor's 60-68 mm range,
3381-3406 is 66.6-66.7 mm, and the reading wanders by about 0.05 mm between events without
the slider being touched.

Monado's `control_ipd_value_decode` accepts only 2- or 4-byte packets (the G1's layout:
ID, proximity, IPD), so on this G2 it rejects every one with "Invalid control ipd distance
packet size" and never sees proximity or IPD.

Report `0x02` has not been seen on the G2.

**Report `0x05` comes only while the screen powers up.** A second capture, started before
SteamVR, caught three, 3-9 s after Oasis opened the headset:

```
+0.0 s  05 00 00 01 00 00 ...                                    00
+0.2 s  05 00 01 01 00 00 ...                                    03
+8.9 s  05 01 01 01 01 59 00 00 00 0a 39 1e 04 00 77 77 00 00 08 b8 11 ed 08 01 00 80 00 80 00 80 00 80 03
```

None came afterwards, with the headset on and off the head. Split by the descriptor's fields:

| Usage (`fffd:`) | Bytes | Seen (first, second, third) | Reading |
|---|---|---|---|
| `0001`, `0005`, `0009`, `0002` | 1 each | `00 00 01 00`, `00 01 01 00`, `01 01 01 01` | Power-up stages. Monado (G1): first and fourth are "display ready". The third message is the backlight on. |
| `0004` | 1 | 0, 0, `0x59` = 89 | Unknown. Not the refresh rate (90 Hz mode). |
| `0006` | 1 | 0 | |
| `0003` | 4 | 0, 0, `00 00 0a 39` | Unknown. |
| `0010`-`0012` | 1 each | 0, 0, 30 / 4 / 0 | Unknown. |
| `0013`, `0014` | 2 each | 0, 0, `0x7777` / 0 | Unknown. |
| `0015` | 1 | 0, 0, 8 | Unknown. |
| `0016`, `0017` | 2 each | 0, 0, 4536 / 2285 | Unknown. Values in this range could be millivolts or a backlight drive level; not shown. |
| `0018` | 1 | 0, 0, 1 | |
| `0019`-`001c` | 2 each | 0, 0, `0x8000` x 4 | Four mid-scale values: four of something at its default (zones? channels?). |
| `001d` | 1 | 0, 3, 3 | |

This is the only report that carries panel state after power-up, and it is sent once. Which
field, if any, is backlight level would need captures under different conditions (60 Hz mode,
a cold headset, Windows) to see what changes.

## What Oasis does at start-up

Seen in the same capture on the sensors device:

- reads the config block twice (`02 0b` / `06` / `04` / `08`), with a `02 04` (`0x04` reply)
  between, and a 25-byte reply to one command that is the same both times;
- sends IMU disable, then enable. Firmware debug text (report `0x03`), in order:
  `RequestImuDisable forSpi=0` (several), `RequestImuEnable forSpi=0`, `ICM start status=0`,
  `OV7251EnableDataReadout`, `CamerasWatchdogHandler fired, frame count: 1`,
  `OV7251StopStreaming`, `CamerasStartStreaming 0`, `OV7251StartStreaming`,
  `OV7251DisableDataReadout`, `OV7251EnableDataReadout`.

So the tracking cameras are OmniVision **OV7251** (640x480 global shutter, matching the config)
and the IMU is driven over SPI.

The config header's unnamed 213-byte field is not empty: it holds the same 10 bytes as
control report `0x0c`, and the 60/90 Hz mode records of reports `0x11` / `0x12`
(`90001 / 1000`, `15933000`; `60000 / 1000`, `23350000`).
