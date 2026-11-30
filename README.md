# HoppieBridge for X-Plane 12

Python plugin for XPPython3 in X-Plane 12 that creates datarefs for _Hoppie's ACARS_ communication.
It can connect to the _SayIntentions_ ACARS server as well.

The idea is to create a bridge for all the developers that would like to use the ACARS service without creating the server communication interface.

## How to use
Other plugins and aircraft talk to the bridge through the datarefs listed below. The plugin takes care of the server connection, polling and message queueing.

The plugin needs your ACARS **logon code**, one for each server. Open the monitor window (menu _Plugins > HoppieBridge > Monitor_, or the command `hoppiebridge/monitor_window_toggle`), select the server, enter the logon and press **SAVE**. The window opens by itself the first time, when no settings have been saved yet.

The monitor window also shows the plugin status and the latest message received.

The bridge is ready when avionics are on, the callsign is set and the first poll succeeded: the dataref `hoppiebridge/comm_ready` tells so.

## Datarefs
Strings:
- `hoppiebridge/send_queue`: JSON string with the message to send to the ACARS server (legacy)
- `hoppiebridge/send_message_to`: destination callsign for a structured message
- `hoppiebridge/send_message_type`: message type for a structured message
- `hoppiebridge/send_message_packet`: message packet for a structured message
- `hoppiebridge/send_callsign`: write here to set / change the callsign
- `hoppiebridge/callsign`: current callsign
- `hoppiebridge/poll_queue`: latest message received, as a JSON string (legacy)
- `hoppiebridge/poll_message_origin`: origin of the latest message received (`poll` or `response`)
- `hoppiebridge/poll_message_from`: source callsign of the latest message received
- `hoppiebridge/poll_message_type`: type of the latest message received
- `hoppiebridge/poll_message_packet`: packet content of the latest message received

Numbers:
- `hoppiebridge/poll_frequency_fast`: set 1 (or any non-zero value) to enable fast polling (12 to 18 seconds), 0 for normal polling (45 to 75 seconds)
- `hoppiebridge/poll_queue_clear`: set 1 (or any non-zero value) to clear the inbox datarefs once the message has been read
- `hoppiebridge/comm_ready`: 1 when the unit has all conditions to work: avionics on, callsign set, poll success

Received messages are published in the poll datarefs, one at a time: while the inbox is not cleared, new messages wait in a queue. Messages to send go in the structured datarefs (all three needed) or, as an alternative, in `send_queue`. The structured datarefs have priority.

## Message format
The messages for Hoppie's ACARS are JSON strings with the following structure:
- `logon`: string, your logon string (added by the plugin)
- `from`: string, your callsign (added by the plugin)
- `to`: string, destination callsign or `SERVER`
- `type`: string, one of `progress`, `cpdlc`, `telex`, `ping`, `inforeq`, `posreq`, `position`, `datareq`, `poll`, or `peek`
- `packet`: string, the actual message to send

Further information can be found at https://www.hoppie.nl/acars/system/tech.html

As datarefs do not permit arrays of data, inbox and outbox are JSON like strings, encoded and decoded before sending to and after receiving from the server.

A string written to `send_queue` is like:

    {"to": "SERVER", "type": "inforeq", "packet": "METAR LIPE"}

A received message is like:

    {"response": "{acars info {LIPE 031350Z 05009KT 010V090 9999 BKN055 28/13 Q1014}}"}

The outbox is checked every 5 seconds. Following Hoppie's ACARS suggestions, the server is polled every 45 to 75 seconds, or every 12 to 18 seconds when fast polling is requested.

## Requirements
- MacOS 10.14, Windows 7 and Linux kernel 4.0 and above
- X-Plane **12.4 and above** (not tested with previous versions, may work)
- pbuckner's [XPPython3 plugin **4.8.0 or above**](https://xppython3.readthedocs.io/en/latest/index.html) (tested using version 4.8.0)

> [!NOTE]
> [XPPython3](https://xppython3.readthedocs.io/en/latest/index.html) now contains all python needed libraries, so it won't be necessary to install Python on the machine anymore. Read carefully XPPython3 plugin documentation.

> [!IMPORTANT]
> **Starting from version 2.3, HoppieBridge requires XPPython3 version 4.8.0 or above!**
> If you wish to keep using previous versions (you really shouldn't), use previous versions of the plugin.

## Installation
Copy or move the whole folder _PI_HoppieBridge_ to:

    X-Plane/Resources/plugins/PythonPlugins/

> [!IMPORTANT]
> Since version 2.3 the plugin is a folder (_PI_HoppieBridge.py_, a _scripts_ package and _version.txt_), not a single file.
> **Delete the old _PI_HoppieBridge.py_ from _PythonPlugins_** before installing it, or two copies of the plugin will be loaded.

The logon codes are saved in _hoppiebridge.prf_ in the X-Plane preferences folder, so they survive an update.

### Automatic updates with the SkunkCrafts Updater

HoppieBridge can be kept up to date with the free [SkunkCrafts Updater](https://updater.skunkcrafts.com) instead of copying the folder by hand.

**What you need**

- **The updater**, in one of its two forms. Use one, not both:
  - the **standalone client ver. 4.2+** (recommended): it runs outside X-Plane;
  - the **in-game plugin**: version 2.5 or newer, installed in `X-Plane/Resources/plugins/SkunkCraftsUpdater` (not tested, should work);
- **HoppieBridge installed once, by hand**, as described above. The updater recognises it through the `skunkcrafts_updater.cfg` file in the `PI_HoppieBridge` folder, so do not rename, move or delete it.

**Updating**

1. Close X-Plane.
2. Open the SkunkCrafts Updater and select your X-Plane folder (standalone client).
3. Update HoppieBridge when it is offered. Both Release and Beta channels are selectable in the updater interface.
4. Start X-Plane.

If something looks wrong after an update, delete the `PI_HoppieBridge` folder, install the latest release again by hand, and let the updater take over from there.

> [!NOTE]
> XPPython3 will create the _PythonPlugins_ folder the first time XP12 runs with the plugin installed.

Copyright (c) 2026, Antonio Golfari
All rights reserved.

This source code is licensed under the BSD-style license found in the
LICENSE file in the root directory of this source tree.
