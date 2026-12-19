"""Connection to the ACARS server (Hoppie and SayIntentions speak the same protocol).

Runs in a worker thread: no X-Plane calls in here.
"""

import threading
from dataclasses import dataclass

import requests

from . import __version__

TIMEOUT = (15, 15)  # connect, read

# kind of request -> what it does, for the error texts
ACTIONS = {'response': ('send message', 'sending message'), 'poll': ('poll data', 'polling data')}


@dataclass(frozen=True)
class AcarsResult:
    kind: str  # 'poll' | 'response' (the server answer to a message sent by the user)
    text: str = ''
    error: str = ''


class Bridge:

    _session: requests.Session | None = None

    @classmethod
    def session(cls) -> requests.Session:
        if cls._session is None:
            cls._session = requests.Session()
            cls._session.headers.update({'User-Agent': f'HoppieBridge/{__version__}'})
        return cls._session

    @classmethod
    def run(cls, url: str, payload: dict, kind: str) -> AcarsResult:
        """POST the payload (a message to send or a poll request) and return what the server answered"""
        action, doing = ACTIONS[kind]
        try:
            response = cls.session().post(url, data=payload, timeout=TIMEOUT)
            if response.status_code != 200:
                return AcarsResult(kind, error=f"Failed to {action}: {response.status_code} {response.reason}")
            if kind == 'response' and 'ok' not in response.text.lower():
                return AcarsResult(kind, error=f"Message Error: {response.text}")
            return AcarsResult(kind, text=response.text)
        except requests.Timeout:
            return AcarsResult(kind, error=f"Timeout occurred while {doing}")
        except requests.RequestException as e:
            return AcarsResult(kind, error=f"Request Error: {e}")


class Job(threading.Thread):
    """One server request, off the X-Plane thread. A daemon thread: it never holds X-Plane back on exit."""

    def __init__(self, url: str, payload: dict, kind: str) -> None:
        super().__init__(name=f"HoppieBridge-{kind}", daemon=True)
        self.url, self.payload, self.kind = url, payload, kind
        self.result: AcarsResult | Exception | None = None

    def run(self) -> None:
        try:
            self.result = Bridge.run(self.url, self.payload, self.kind)
        except Exception as e:
            self.result = e
