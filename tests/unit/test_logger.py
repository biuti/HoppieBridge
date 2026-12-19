import importlib
import logging
from types import SimpleNamespace

import pytest

from PI_HoppieBridge import scripts
from PI_HoppieBridge.scripts import logger


def record(msg="message", level=logging.WARNING, lineno=10, args=(), exc=None, module="mod"):
    r = logging.LogRecord("HoppieBridge", level, f"/x/{module}.py", lineno, msg, args, exc)
    r.module = module
    return r


class Clock:
    now = 100.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(logger, "time", SimpleNamespace(monotonic=c))
    return c


@pytest.fixture
def global_logger():
    """The plugin logger is a global of the logging module: leave it as found."""
    log = logging.getLogger(logger.NAME)
    handlers, level, propagate = log.handlers[:], log.level, log.propagate
    yield log
    log.handlers[:], log.level, log.propagate = handlers, level, propagate


# ---------------- Formatter ----------------

@pytest.mark.parametrize("level, mark", [
    (logging.DEBUG, " * "), (logging.INFO, " "), (logging.WARNING, " ** "),
    (logging.ERROR, " *** "), (logging.CRITICAL, " *** "),
])
def test_formatter_puts_a_level_mark_after_the_module(level, mark):
    assert logger.Formatter("%(message)s").format(record("text", level, module="dref")) == f"[dref]{mark}text"


def test_formatter_formats_the_arguments():
    assert logger.Formatter("%(message)s").format(record("%s and %d", args=("a", 3))) == "[mod] ** a and 3"


# ---------------- Throttle ----------------

def test_throttle_lets_the_first_warning_through_and_mutes_identical_ones(clock):
    t = logger.Throttle(60)
    assert t.filter(record("same")) is True
    clock.now += 59
    assert t.filter(record("same")) is False
    assert t.filter(record("same")) is False


def test_throttle_reports_how_many_were_muted_after_the_window(clock):
    t = logger.Throttle(60)
    t.filter(record("same"))
    for _ in range(3):
        t.filter(record("same"))
    clock.now += 60
    again = record("same")
    assert t.filter(again) is True
    assert again.getMessage() == "same (3 more identical messages muted)"
    clock.now += 60
    quiet = record("same")
    assert t.filter(quiet) is True and quiet.getMessage() == "same"      # nothing muted this time


def test_throttle_never_mutes_debug_and_info(clock):
    t = logger.Throttle(60)
    for level in (logging.DEBUG, logging.INFO):
        assert all(t.filter(record("same", level)) for _ in range(5))


def test_throttle_tells_messages_apart(clock):
    t = logger.Throttle(60)
    assert t.filter(record("one")) and t.filter(record("two"))
    assert t.filter(record("one", lineno=11))                              # same text, another place in the code
    assert t.filter(record("one", level=logging.ERROR, lineno=12))


def test_throttle_compares_the_formatted_message_and_the_exception(clock):
    t = logger.Throttle(60)
    assert t.filter(record("value %s", args=("A",)))
    assert t.filter(record("value %s", args=("B",)))
    assert not t.filter(record("value %s", args=("A",)))

    exc = lambda text: (ValueError, ValueError(text), None)
    assert t.filter(record("failed", exc=exc("x")))
    assert t.filter(record("failed", exc=exc("y")))
    assert not t.filter(record("failed", exc=exc("x")))


def test_throttle_memory_stays_bounded(clock):
    t = logger.Throttle(60)
    for i in range(300):
        t.filter(record(f"message {i}"))
    assert len(t._seen) <= 257


# ---------------- Handler ----------------

def test_handler_writes_to_stderr_outside_x_plane(capsys, monkeypatch):
    monkeypatch.setattr(logger, "xp", None)
    h = logger.Handler()
    h.setFormatter(logger.Formatter("%(message)s"))
    h.emit(record("hello", module="dref"))
    assert capsys.readouterr().err == "[dref] ** hello\n"


def test_handler_writes_to_xp_log_inside_x_plane(monkeypatch, capsys):
    lines = []
    monkeypatch.setattr(logger, "xp", SimpleNamespace(log=lines.append))
    h = logger.Handler()
    h.setFormatter(logger.Formatter("%(message)s"))
    h.emit(record("hello", logging.INFO, module="dref"))
    assert lines == ["[dref] hello"] and capsys.readouterr().err == ""


def test_handler_honours_a_redirected_stderr(monkeypatch, capsys):
    monkeypatch.setattr(logger, "xp", None)
    h = logger.Handler()
    h.setFormatter(logger.Formatter("%(message)s"))
    h.emit(record("one"))
    h.emit(record("two"))
    assert capsys.readouterr().err.count("\n") == 2


def test_handler_never_raises_into_the_plugin(monkeypatch, capsys):
    def broken(message):
        raise OSError("log file gone")

    monkeypatch.setattr(logger, "xp", SimpleNamespace(log=broken))
    h = logger.Handler()
    h.setFormatter(logger.Formatter("%(message)s"))
    h.emit(record("hello"))                                                # must not raise


# ---------------- setup ----------------

def test_setup_is_idempotent(global_logger):
    for _ in range(3):
        log = logger.setup()
    assert log is global_logger and len(log.handlers) == 1 and log.propagate is False


def test_setup_installs_the_throttle_and_the_formatter(global_logger):
    handler = logger.setup().handlers[0]
    assert isinstance(handler, logger.Handler) and isinstance(handler.formatter, logger.Formatter)
    assert any(isinstance(f, logger.Throttle) for f in handler.filters)


def test_setup_replaces_old_handlers_on_reload(global_logger):
    old = logging.NullHandler()
    global_logger.addHandler(old)
    logger.setup()
    assert old not in global_logger.handlers


@pytest.mark.parametrize("version, level", [
    ("2.3-beta.1", logging.DEBUG), ("2.3-ALPHA.2", logging.DEBUG), ("2.3", logging.INFO), ("unknown", logging.INFO),
])
def test_beta_and_alpha_builds_log_everything_releases_info_and_above(monkeypatch, global_logger, version, level):
    monkeypatch.setattr(scripts, "__version__", version)
    try:
        importlib.reload(logger)
        assert logger.setup().level == level
    finally:
        monkeypatch.undo()
        importlib.reload(logger)                                           # the real version again
        logger.setup()


def test_the_package_logger_is_this_plugins():
    assert scripts.log is logging.getLogger("HoppieBridge") and logger.NAME == "HoppieBridge"
