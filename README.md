# Deye Clock for Home Assistant

Keeps the clock of a Deye inverter right. It works through the Bluetooth
connection of [Deye Local](https://github.com/maxbanton/hass-deye-local), so it
needs no cloud and no extra hardware.

*[Українською](README.uk.md)*

An inverter clock that is a few minutes off starts and ends every Time of Use
slot at the wrong moment. When the clocks change for daylight saving time it can
be off by a whole hour, and the battery then charges at the day rate.

## What it does

- Checks the inverter clock once a day, after a restart of Home Assistant, and
  within a minute of the switch to or from daylight saving time.
- Corrects the clock when it is off by more than 20 seconds, then reads it back.
- Tries again every 5 minutes, up to 12 times, when the inverter cannot be
  reached. After that it shows a repair issue in Home Assistant.

It adds two entities to the inverter's device page:

| Entity | Purpose |
| --- | --- |
| Clock difference | Inverter time minus Home Assistant time, at the last check |
| Sync clock | Checks the clock now |

## Time zone

The inverter is set to the local time of Home Assistant, so the time zone under
**Settings → System → General** has to be right. Where the clocks do not change,
there is no switch to follow and only the daily check is left.

If you keep the inverter on standard time all year while your time zone has
daylight saving time, do not use this integration: in summer it moves the
inverter clock one hour ahead. This cannot be turned off.

## Keep Time Syncs on

The inverter's screen has the option **Basic Setting → Time Syncs**; the name can
differ between models. **Leave it on.** With it off, a Deye single-phase hybrid
confirmed every write of the clock but kept its own time, and Deye Clock reported
that the inverter did not take the new time. With it on again, the next write
worked.

An inverter with a data logger that is online can also get its time from the Deye
cloud, so check the time zone of your plant in the Deye app: with a wrong one the
cloud could move the clock, and it would stay wrong until the next check.

## Safety

- It writes the three clock registers and nothing else.
- It writes only after two reads in a row agree.
- It does not correct a difference of more than 2 hours, and changes nothing
  within 15 minutes of midnight, when the inverter resets its daily counters.

## Requirements

- Home Assistant 2026.10 or newer, with the right time zone set
- Deye Local, set up and working

| Inverter | Status |
| --- | --- |
| Single phase hybrid | The same clock code, in an earlier form, was used on one SUN-6K-SG06LP1-EU-BM2 (M5406 logger, Deye Local 0.7.1b4 with local changes to its Bluetooth transport) |
| Other models | Uses the clock registers Deye Local lists for the model. Not tested |

Deye Local has no public interface for other integrations, so this one uses its
internals. An update of Deye Local may break it. If that happens the clock is
simply no longer corrected, and a repair issue tells you so.

## Installation

1. In the Marketplace of Home Assistant (or in HACS on older versions), add
   `https://github.com/Ustymenko/hass-deye-clock` as a custom repository of the
   type *Integration*, and install **Deye Clock**. Or copy
   `custom_components/deye_clock` into your `config/custom_components` folder.
2. Restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration → Deye Clock** and
   choose your inverter.

The time of the daily check and the allowed difference are in the options.

## License

[MIT](LICENSE). Not affiliated with Deye.
