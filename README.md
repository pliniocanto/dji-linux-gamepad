# DJI Linux Gamepad

A native Linux gamepad bridge for DJI RC-Nx remote
controllers, designed for FPV drone simulators.

Connect your DJI remote controller via USB and use it
as a virtual gamepad on Linux through the DJI DUML
protocol and the Linux uinput subsystem.

## Features

- Native Linux support
- USB serial communication using DJI DUML
- Virtual gamepad through evdev and uinput
- Four independent joystick axes
- Gimbal wheel mapped to gamepad buttons
- 50 Hz polling
- Automatic axis reset on communication timeout
- DUML CRC8 and CRC16 validation
- No Wine or proprietary drivers required
- No firmware modifications

## Tested Environment

| Component | Status |
|---|---|
| DJI RC-Nx controller (USB 2ca3:1020) | Tested |
| Ubuntu Linux | Tested |
| Python 3.14.4 | Tested |
| Steam | Tested |
| Liftoff FPV Drone Racing | Tested |

Other DJI RC-Nx models and Linux distributions may
work but have not been independently validated.

## Architecture

```mermaid
flowchart TD
    A[DJI Remote Controller] -->|USB| B[Linux CDC ACM]
    B --> C[PySerial]
    C --> D[DJI DUML Protocol]
    D --> E[Axis Normalization]
    E --> F[evdev / uinput]
    F --> G[Virtual Gamepad]
    G --> H[Steam / Liftoff]
```

## Installation

Install system dependencies:

```bash
sudo apt install python3 python3-venv python3-dev build-essential
```

Grant serial port access:

```bash
sudo usermod -aG dialout "$USER"
newgrp dialout
```

Create a Python virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Check uinput permissions:

```bash
test -w /dev/uinput && echo "uinput OK"
```

If uinput is unavailable, load the kernel module:

```bash
sudo modprobe uinput
```

Your user must have write access to /dev/uinput.

## Usage

1. Keep the aircraft powered off.
2. Power on the DJI remote controller.
3. Connect it to your computer using a USB data cable.
4. Activate the Python virtual environment.
5. Start the gamepad bridge:

```bash
python main.py
```

To specify a different serial port:

```bash
python main.py -p /dev/ttyACM1
```

Keep the application running while using the simulator.

## Controller Mapping

| Physical input | Virtual axis | FPV Mode 2 |
|---|---|---|
| Left stick horizontal | ABS_X | Yaw |
| Left stick vertical | ABS_Y | Throttle |
| Right stick horizontal | ABS_RX | Roll |
| Right stick vertical | ABS_RY | Pitch |
| Gimbal wheel | Gamepad buttons | Auxiliary actions |

## Diagnostics

List available serial ports:

```bash
python -m serial.tools.list_ports -v
```

Test raw joystick values:

```bash
python tools/probe.py -p /dev/ttyACM0
```

Inspect DUML packets:

```bash
python tools/probe_debug.py -p /dev/ttyACM0
```

## Steam and Liftoff

Start the bridge before launching the simulator.

Open Steam Settings > Controller and verify that
DJI RC-Nx Virtual Gamepad is detected.

Launch Liftoff and calibrate the controller.

## Roadmap

- [x] DJI DUML serial communication
- [x] Native Linux virtual gamepad
- [x] Steam integration
- [x] Liftoff compatibility
- [ ] Automatic serial port detection
- [ ] Automatic USB reconnection
- [ ] Configurable deadzone and sensitivity
- [ ] Graphical calibration interface
- [ ] Linux installation package

## Acknowledgements

The DUML protocol implementation is derived from:

https://github.com/KrysKernel/DJI-RC-Nx-Simulator-Gamepad

Thanks to the original authors and contributors for
their reverse-engineering work.

This project adapts the original implementation for
native Linux gamepad support using evdev and uinput.

## License

GNU General Public License v3.0.

See the LICENSE file for details.

## Disclaimer

This is an unofficial community project and is not
affiliated with, endorsed by, or supported by DJI.

Intended for simulator use only.
