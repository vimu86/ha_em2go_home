# EM2GO Home Wallbox for Home Assistant

Custom integration to monitor and control an EM2GO Home series wallbox locally over Modbus TCP.

> **Early version.** Reading values, starting and stopping, the charging current limit, and single-phase charging were tested on one wallbox (`EMH011AC1RW`). Check the values and controls on your own unit before relying on them.

## Features

- Setup in the Home Assistant UI, all entities on one device page
- Status, error, cable, power, current, voltage, energy and session sensors
- Controls for charging current limit, fallback current, communication timeout, charge mode and number of phases
- Start and stop buttons, available only in charge mode "On command / RFID"
- An error message in Home Assistant when the wallbox does not accept a change
- English and German

## Requirements

- Home Assistant 2026.10 or newer
- An EM2GO Home wallbox with **load balancing** and **Modbus TCP** enabled in its menu
- A static or reserved IP address for the wallbox

## Installation

1. In HACS, open the menu, choose **Custom repositories**, and add `https://github.com/vimu86/ha_em2go_home` as type **Integration**.
2. Download **EM2GO Home Wallbox** and restart Home Assistant.
3. Go to **Settings > Devices & services > Add integration** and search for **EM2GO Home Wallbox**.

Without HACS, copy `custom_components/em2go_home` into the `custom_components` folder of your Home Assistant configuration and restart.

### Coming from the YAML package

Remove the [YAML package](https://github.com/vimu86/ha_em2go) and restart before adding this integration, because the wallbox may not accept two Modbus connections at once. The integration creates new entities, so dashboards and automations need the new entity IDs.

## Communication timeout

The wallbox switches to its fallback current when it receives no Modbus communication for a set time. Setup suggests 60 s and saves it in the wallbox; leave the field empty to keep the current value. You can change it later with the **Communication timeout** control on the device page. Keep it longer than the polling interval.

## Options

- **Polling interval** (default 10 s): keep it shorter than the communication timeout.
- **Multiply power per phase by 10** (default on): the register guide documents phase power in watts, but one tested `EMH011AC1RW` (hardware E22_1.3, software E3C_1.7) reported about a tenth of that. Turn it off if the sum of the phases is ten times the total power.

## Good to know

- The maximum current set in the EM2GO app was observed to be a ceiling that Modbus cannot exceed. Set it to your desired upper limit before enabling load balancing.
- If Home Assistant stops, the wallbox applies the fallback current after the communication timeout. Choose both values accordingly.
- Modbus TCP has no authentication or encryption. Keep the wallbox on a trusted network and never expose port 502 to the internet.

## Development

```sh
pip install -r requirements_test.txt
ruff check . && pytest
```

## Credits and license

The integration is based on the [EM2GO Home Modbus register guide](https://wallboxcenter.de/wp-content/uploads/2024/06/EM2GO-Home-Wallbox-11kw-Modbus-Register.pdf). HgoP's [Home Assistant Community thread](https://community.home-assistant.io/t/em2go-ac-wallbox-home-ev-charger-in-home-assistant/868686) inspired the original YAML package. The ×10 factor for per-phase power was already used in HgoP's configuration and matches readings on the author's unit.

MIT licensed. This project is not affiliated with or endorsed by EM2GO. Product names belong to their owners.
