# 🏠 Vesta/Climax Local Integration for Home Assistant

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![GitHub Release](https://img.shields.io/github/v/release/mphel44/vesta-local-ha)](https://github.com/mphel44/vesta-local-ha/releases)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

A Home Assistant custom integration for **local control** of Vesta/Climax alarm panels (HSGW-MAX series and compatible models). This integration communicates directly with your panel over your local network - **no cloud required**.

## 🙏 Acknowledgements

This integration is inspired by [koying's smarthomesec_ha](https://github.com/koying/smarthomesec_ha), an integration that talks to the Smarthomesec website. This version has been adapted to communicate locally with the panel instead. Thanks to koying for the original work!

## ✨ Features

- 🔒 **100% Local Control** - All communication stays on your local network
- ⚡ **Responsive** - 5-second polling interval by default, configurable down to 2 seconds
- 🚨 **Alarm Control Panel** - Arm/Disarm in multiple modes (Away, Home, Night) - no code required
- 🔔 **Triggered State Detection** - Real-time alarm trigger detection via Contact ID events
- 📡 **Binary Sensors** - Door contacts, motion detectors, smoke/CO detectors, water leak sensors, glass break detectors
- 🔋 **Device Battery Monitoring** - Dedicated battery status sensor for each wireless device
- 📜 **Event Log** - Access the panel's event history
- 📋 **Per-device Event Log** - Each device gets a "Last Event" sensor with its full event history

## 📦 Installation

### HACS (Recommended)

1. Open HACS in Home Assistant
2. Click on "Integrations"
3. Click the three dots menu (top right) and select "Custom repositories"
4. Add this repository URL: `https://github.com/mphel44/vesta-local-ha`
5. Select "Integration" as the category
6. Click "Add"
7. Search for "Vesta/Climax Local" and install it
8. Restart Home Assistant

### Manual Installation

1. Download the latest release from the [releases page](https://github.com/mphel44/vesta-local-ha/releases)
2. Extract the `custom_components/vesta_local` folder to your Home Assistant `config/custom_components/` directory
3. Restart Home Assistant

## ⚙️ Configuration

### Automatic Discovery

If your panel supports Zeroconf/mDNS, Home Assistant will automatically detect it and prompt you to set it up.

### Manual Setup

1. Go to **Settings** > **Devices & Services**
2. Click **Add Integration**
3. Search for "Vesta/Climax Local"
4. Enter your panel's details:
   - **Host**: IP address or hostname of your panel (e.g., `192.168.1.100`)
   - **Username**: Panel username (default: `admin`)
   - **Password**: Panel password (default: `cX+HsA*7F1`)
   - **Use HTTPS**: Enable if your panel uses HTTPS (e.g., via a reverse proxy)

> **Note**: The default credentials can be found on page 9 of the [installation manual](https://www.scribd.com/document/715294461/Vesta-HSGW-MAX-20220330). The username and password can be changed later in the panel configuration webpage.

### Direct Connection (Default)

For direct connection to your panel on your local network:
- Leave "Use HTTPS" unchecked
- Enter the panel's local IP address (e.g., `192.168.1.100`)
- The integration will use HTTP on port 80

### Via Reverse Proxy

If you access your panel through a reverse proxy with HTTPS:
- Check "Use HTTPS"
- Enter your proxy hostname (e.g., `vesta.yourdomain.com`)
- The integration will use HTTPS

## 🚨 Alarm Control

The alarm control panel entity supports the following modes:
- **Disarm** - Disarm the alarm system
- **Arm Away** - Full arm mode
- **Arm Home** - Home arm mode (partial perimeter)
- **Arm Night** - Night arm mode
- **Triggered** - Automatically detected when an alarm is triggered

> **Note**: No code is required to arm or disarm the alarm through this integration. The panel authenticates via HTTP Basic Auth with your configured credentials.

### Triggered State Detection

The integration monitors reported events from the panel to detect alarm triggers in real-time. The alarm state changes to **Triggered** when:
- The most recent event has `new_event == "Trigger"`
- The Contact ID code (`cid_event`) is one of: `130` (Burglary), `131` (Perimeter), or `132` (Interior)

The triggered state automatically resets when a new event occurs (disarm or restore).

## 🎛️ Supported Devices

### Alarm Panel
- Climax/Vesta HSGW-MAX series
- Other Vesta-compatible panels with local HTTP API

### Sensors (automatically detected)
| Device Type | Home Assistant Entity |
|-------------|----------------------|
| 🚪 Door Contact | Binary Sensor (Door) |
| 🏃 PIR / IR Motion (`IR`, `PIR`, `IR Camera`) | Binary Sensor (Motion) — see note below |
| 🔥 Smoke Detector | Binary Sensor (Smoke) |
| 💨 CO Detector | Binary Sensor (CO) |
| 💧 Water Leak Sensor | Binary Sensor (Moisture) |
| 🪟 Glass Break Detector | Binary Sensor (Vibration) |

> **Note on motion sensors**: wired PIRs and PIR cameras never report a
> `status` in the panel's device list, so their motion sensor is derived from
> the event log instead: a `Response` entry for the zone turns it on for 30
> seconds. **By default the panel only writes those entries while the system
> is armed**, so the sensor stays `off` when disarmed. To get motion while
> disarmed, enable reporting for that zone in the panel's own configuration
> page — be aware that making a battery-powered detector transmit on every
> detection shortens its battery life considerably.


### Diagnostic Sensors
- 📶 GSM Signal Strength (%)
- 🔋 Panel Battery Status
- 🔌 AC Power Status
- 📜 Event Log (last event + 20 most recent events in attributes)
- 📋 Per-device Last Event (last action + 20 most recent device events in attributes)
- 🪫 Per-device Battery Status (Low Battery alerts)
- ⚠️ Per-device Condition (on when the panel reports a problem, e.g. supervision failure; condition text, bypass and supervision in attributes)
- 🔓 Per-device Tamper

## 🧪 Development

```bash
pip install -r requirements_test.txt
pytest
```

The JSON files under `tests/fixtures/` are **real answers from a panel**
(a Climax Hybrid Panel Lite, contributed by [@B1oko](https://github.com/B1oko)),
with credentials removed. They are the reference for what the hardware
actually sends, which differs from the documentation in places: `su` is an
integer while `cond_ok` is a string, `bypass` is `"Yes"`/`"No"` text, and a
device name can be empty. Add a fixture rather than a hand-written payload
when you add support for a device type.

## 🛠️ Technical Details

### API Endpoints

| Endpoint | Description |
|----------|-------------|
| `/action/panelCondGet` | Get panel status (mode, battery, GSM signal) |
| `/action/deviceListGet` | Get list of all enrolled devices |
| `/action/panelCondPost` | Set alarm mode |
| `/action/logsGet` | Get event history (POST with `max_count`) |
| `/action/reportEventListGet` | Get reported events for triggered state detection (POST with `max_count`) |

### Polling

- Default interval: 5 seconds, configurable between 2 and 300 seconds in the
  integration options (Settings -> Devices & Services -> Vesta/Climax Local ->
  Configure)
- Panel status, device list, and event log are fetched concurrently for efficiency
- Exponential backoff retry logic for network resilience

Lowering the interval makes every entity react sooner, at the cost of more
requests to the panel: each cycle is four concurrent CGI calls, and `logsGet`
is by far the heaviest. Two caveats apply to the motion sensors derived from
the event log (wired PIRs and PIR cameras, which report no status of their
own):

- They stay on for 30 seconds after an event regardless of the interval, so a
  faster poll makes them turn on sooner but not off sooner.
- The panel only logs their events while armed, unless the zone is configured
  to always report. No polling interval changes that -- it is a panel setting.

## 🤝 Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## ⚠️ Disclaimer

This integration is not affiliated with, endorsed by, or connected to Climax Technology or Vesta. All product names, logos, and brands are property of their respective owners.
