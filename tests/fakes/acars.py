"""Fakes for the ACARS side: a scripted server instead of the network, a clock the test moves."""
from collections import deque
from dataclasses import dataclass


@dataclass
class Request:
    url: str
    kind: str          # 'poll' | 'response'
    payload: dict


@dataclass
class Fail:
    """A server answer that is an error (connection problem, HTTP error, message refused)"""
    text: str


class ScriptedServer:
    """Stands in for Bridge.run: records every request, answers with what the test queued
    ('ok' when nothing is queued). A str is the text of the reply, Fail an error, an Exception is raised."""

    def __init__(self, acars_result):
        self.acars_result = acars_result
        self.replies: deque = deque()
        self.requests: list[Request] = []

    def reply(self, *items) -> None:
        self.replies.extend(items)

    def run(self, url, payload, kind):
        self.requests.append(Request(url, kind, dict(payload)))
        item = self.replies.popleft() if self.replies else "ok"
        if isinstance(item, Exception):
            raise item
        if isinstance(item, Fail):
            return self.acars_result(kind, error=item.text)
        return self.acars_result(kind, text=item)

    @property
    def polls(self) -> list[Request]:
        return [r for r in self.requests if r.kind == "poll"]

    @property
    def sent(self) -> list[Request]:
        return [r for r in self.requests if r.kind == "response"]


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds
