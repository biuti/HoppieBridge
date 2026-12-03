"""
HoppieBridge
X-Plane plugin

Creates datarefs to exchange messages with Hoppie's ACARS or SayIntentions ACARS server, so other
plugins and aircraft can use the service without implementing the server communication.
The datarefs are documented in scripts/dref.py and in the README.

Copyright (c) 2026, Antonio Golfari
All rights reserved.

This source code is licensed under the BSD-style license found in the
LICENSE file in the root directory of this source tree.
"""

import json
import random
from collections import deque
from pathlib import Path
from time import monotonic
from typing import NamedTuple

from .scripts import __version__, create_command, log, xp
from .scripts.acars import Message, split_hoppie_poll
from .scripts.bridge import Job
from .scripts.dref import Dref
from .scripts.widget import MonitorWindow

# XPPython3 required plugin parameters
NAME = 'HoppieBridge'
SIG = 'xppython3.hoppiebridge'
DESC = 'Simple Python script to add drefs for Hoppie\'s ACARS'
COMMAND_ORIGIN = 'hoppiebridge'


class Server(NamedTuple):
    label: str
    url: str


SERVERS = {
    'hoppie': Server('Hoppie', 'https://www.hoppie.nl/acars/system/connect.html'),
    'sayintentions': Server('SayIntentions', 'https://acars.sayintentions.ai/acars/system/connect.html'),
}

# Flight loop interval: positive numbers are seconds, 0 disabled, negative numbers are cycles
DEFAULT_SCHEDULE = 5

# ACARS poll frequency schedule (random seconds in the range)
POLL_DEFAULT_SCHEDULE = (45, 75)
POLL_FAST_SCHEDULE = (12, 18)

MONITOR_POS = (100, 500)


class PythonInterface:
    """X-Plane plugin: flight loop state machine, menu, command, widget handler"""

    def __init__(self) -> None:
        self.name = f"{NAME} - v{__version__}"
        self.sig = SIG
        self.desc = DESC

        self.config_file = Path(xp.getPrefsPath()).parent / 'hoppiebridge.prf'

        # settings
        self.server = 'hoppie'  # key of SERVERS
        self.logons = {name: '' for name in SERVERS}
        self.first_run = not self.load_settings()  # no settings yet: the monitor window opens at start

        # datarefs are created in XPluginEnable: string datarefs need the plugin enabled
        self.dref: Dref | None = None

        # network calls never run on the X-Plane thread
        self.task: Job | None = None
        self.next_poll_time = 0.0
        self.pending_inbox: deque[Message] = deque()  # received while the inbox is not empty

        # monitor window
        self.monitor: MonitorWindow | None = None
        self._status = ''  # text displayed in the monitor info line
        self.last_message: Message | None = None
        self.message_changed = False

        self.loop_id = None
        self.main_menu = self.create_main_menu()
        self.commands = self.create_commands()

    # ---- state ----------------------------------------------------------------------

    @property
    def logon(self) -> str:
        return self.logons[self.server]

    @property
    def status(self) -> str:
        return self._status

    @status.setter
    def status(self, text: str) -> None:
        if text != self._status:
            log.debug("status: %s", text)
            self._status = text

    @property
    def time_to_poll(self) -> bool:
        return monotonic() >= self.next_poll_time

    def poll_interval(self) -> int:
        low, high = POLL_FAST_SCHEDULE if self.dref.fast_poll else POLL_DEFAULT_SCHEDULE
        return random.randint(low, high)

    # ---- settings -------------------------------------------------------------------

    def load_settings(self) -> bool:
        """True if saved settings were found. A corrupted file is like a missing one"""
        try:
            data = json.loads(self.config_file.read_text(encoding='utf-8')).get('settings')
        except FileNotFoundError:
            return False
        except (OSError, ValueError, AttributeError) as e:
            log.warning("settings not loaded: %s", e)
            return False
        if not data:
            return False
        # versions before 2.2 saved a single 'logon', for Hoppie
        self.logons['hoppie'] = data.get('logon', data.get('hoppie_logon', ''))
        self.logons['sayintentions'] = data.get('sayintentions_logon', '')
        self.server = 'hoppie' if data.get('selected_server', 'hoppie') == 'hoppie' else 'sayintentions'
        return True

    def save_settings(self) -> None:
        data = {'settings': {
            'hoppie_logon': self.logons['hoppie'],
            'sayintentions_logon': self.logons['sayintentions'],
            'selected_server': self.server,
        }}
        try:
            self.config_file.write_text(json.dumps(data), encoding='utf-8')
        except OSError as e:
            log.error("settings not saved: %s", e)
            self.status = "Error saving settings"

    # ---- menu, command, monitor window ----------------------------------------------

    def create_main_menu(self):
        menu = xp.createMenu('HoppieBridge', handler=self.menu_callback)
        xp.appendMenuItem(menu, 'Monitor', 1)
        return menu

    def menu_callback(self, menu_ref, item) -> None:
        if item == 1:
            self.show_monitor()

    def create_commands(self) -> list:
        return [create_command(
            name=f"{COMMAND_ORIGIN}/monitor_window_toggle",
            description="Toggle HoppieBridge monitor window.",
            callback=self.toggle_monitor,
        )]

    def show_monitor(self) -> None:
        if self.monitor is None:
            self.monitor = MonitorWindow(*MONITOR_POS, self.server, self.logon)
            xp.addWidgetCallback(self.monitor.widget, self.monitor_handler)
            self.message_changed = self.last_message is not None
        else:
            self.monitor.set_window_visible()

    def toggle_monitor(self, phase: int, duration: float) -> None:
        if phase > 0:
            return
        if self.monitor is None:
            self.show_monitor()
        else:
            self.monitor.toggle_window()

    def monitor_handler(self, message, widget, param1, param2) -> int:
        """Called by X-Plane on every widget message"""
        w = self.monitor
        if w is None:
            return 1

        w.check_info_line(self.status)
        if self.message_changed and self.last_message:
            w.show_message(self.last_message)
            self.message_changed = False

        if message == xp.Message_CloseButtonPushed:
            w.hide_window()
            return 1

        if message == xp.Msg_ButtonStateChanged and param1 in w.server_buttons:
            self.server = w.select_server(param1)
            log.debug("server selected: %s", self.server)
            self.save_settings()
            w.setup_widget(self.server, self.logon)
            return 1

        if message == xp.Msg_PushButtonPressed:
            if param1 == w.popout_button:
                w.switch_window_position()
                return 0
            if param1 == w.save_button:
                self.logons[self.server] = xp.getWidgetDescriptor(w.logon_input).strip()
                self.save_settings()
                self.status = 'settings saved'
                w.setup_widget(self.server, self.logon)
                return 1
            if param1 == w.edit_button:
                xp.setWidgetDescriptor(w.logon_input, self.logon)
                w.setup_widget(self.server)
                return 1
        return 0

    # ---- flight loop ----------------------------------------------------------------

    def loop_callback(self, last_call, elapsed, counter, ref_con) -> float:
        try:
            self.step()
        except Exception:
            log.exception("unmanaged error in flight loop")
        return DEFAULT_SCHEDULE

    def not_ready(self, reason: str) -> None:
        self.status = reason
        if self.dref:
            self.dref.comm_ready = False

    def step(self) -> None:
        dref = self.dref
        if dref is None:
            return self.not_ready("System Error")
        if not dref.avionics_powered:
            return self.not_ready("System off")
        if not self.logon:
            return self.not_ready(f"Set {SERVERS[self.server].label} Logon")

        if dref.send_callsign:
            dref.callsign = dref.send_callsign
            dref.send_callsign = ""
        if not dref.callsign:
            return self.not_ready("waiting for callsign ...")

        if dref.clear_requested:
            log.debug("clearing inbox")
            dref.clear_inbox()
        if self.pending_inbox and not dref.inbox:
            self.publish(self.pending_inbox.popleft())

        if self.task:
            self.collect_result()
        else:
            self.poll_or_send()

    def poll_or_send(self) -> None:
        """Start the next job: send the message waiting in the outbox, or poll if it's time"""
        dref = self.dref
        message = dref.outbox if dref.comm_ready else {}
        if message:
            message = {**message, 'from': dref.callsign}
            log.info("ACARS message sent (logon omitted): %s", message)
            payload = {**message, 'logon': self.logon}
            dref.clear_outbox()
            kind = 'response'
        elif not dref.comm_ready or self.time_to_poll:
            # time to poll messages, or to establish the initial communication
            payload = {'logon': self.logon, 'from': dref.callsign, 'to': dref.callsign, 'type': 'poll'}
            kind = 'poll'
        else:
            self.status = "ACARS idle"
            return

        # debug builds: exactly what goes to the server (the logon is never logged)
        log.debug("to server (%s) %s: %s", kind, SERVERS[self.server].url, {**payload, 'logon': '***'})
        self.task = Job(SERVERS[self.server].url, payload, kind)
        self.task.start()
        self.next_poll_time = monotonic() + self.poll_interval()

    def collect_result(self) -> None:
        """Collect the answer of the running job, if it is there"""
        if self.task.is_alive():
            return
        result, self.task = self.task.result, None
        if isinstance(result, Exception):
            self.status = "Connection task failed"
            log.error("ACARS task failed: %s", result)
            return

        if result.error:
            self.status = "ACARS Error"
            log.error("ACARS %s error: %s", result.kind, result.error)
            return

        # debug builds: exactly what the server answered, repr keeps line breaks and spaces visible
        log.debug("from server (%s): %r", result.kind, result.text)
        raw = result.text.strip()
        if not raw:
            return

        if not self.dref.comm_ready and raw.lower() == 'ok':
            # first successful poll
            self.dref.comm_ready = True
            self.status = "ACARS ready"
            log.info("communication ready")
            return

        if raw.lower() != 'ok':  # successful empty polls answer 'ok': not worth the log
            log.info("ACARS %s message received: %s", result.kind, raw)
        # chained packets are published one by one; no structured block found: a single message
        blocks = split_hoppie_poll(raw) or [raw]
        self.status = "New Message received ..." if len(blocks) == 1 else f"{len(blocks)} Chained Messages received ..."
        for block in blocks:
            message = {result.kind: block}
            if not self.dref.inbox:
                self.publish(message)
            else:
                self.pending_inbox.append(message)
                self.status = "a New Message has been queued ..."

    def publish(self, message: Message) -> None:
        """Message to the inbox datarefs and to the monitor"""
        self.dref.publish(message)
        self.last_message = message
        self.message_changed = True

    # ---- X-Plane lifecycle ----------------------------------------------------------

    def XPluginStart(self) -> tuple[str, str, str]:
        return self.name, self.sig, self.desc

    def XPluginEnable(self) -> int:
        xp.enableFeature("XPLM_USE_NATIVE_WIDGET_WINDOWS", 1)
        if self.dref is None:
            try:
                self.dref = Dref()
            except Exception as e:
                log.error("datarefs not created: %s", e)
        if self.loop_id is None:
            self.loop_id = xp.createFlightLoop(self.loop_callback, phase=1)
            xp.scheduleFlightLoop(self.loop_id, interval=DEFAULT_SCHEDULE)
            log.info("flight loop created, ID %s", self.loop_id)
        if self.first_run:
            self.show_monitor()
        return 1

    def XPluginDisable(self) -> None:
        pass

    def XPluginStop(self) -> None:
        """Called once by X-Plane on quit (or when plugins are exiting as part of reload)"""
        xp.destroyFlightLoop(self.loop_id)
        if self.monitor:
            self.save_settings()
            self.monitor.destroy()
        xp.destroyMenu(self.main_menu)
        log.info("flight loop closed, widgets and menu destroyed, exiting ...")
