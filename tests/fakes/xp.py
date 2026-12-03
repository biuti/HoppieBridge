"""Fake of the XPPython3 API (`xp`, `XPPython3.utils.datarefs`, `XPPython3.utils.commands`).

Only what the plugin calls is implemented. Anything else raises AttributeError on purpose:
a missing fake function is a signal to add it here, not something to hide behind a MagicMock.
"""
import itertools
import sys
import types

# ---- constants: stable distinct ints, created on first use (Font_Proportional, WidgetClass_*, ...) ----
_counter = itertools.count(1000)
_constants: dict[str, int] = {}

VERSION = "fake-4.8.0"


def __getattr__(name: str):
    # module-level __getattr__: only called for names not defined below
    if name[:1].isupper():
        return _constants.setdefault(name, next(_counter))
    raise AttributeError(f"fake xp has no '{name}': add it to tests/fakes/xp.py")


class Sim:
    """Everything the plugin can observe or leave behind in the 'simulator'."""

    def __init__(self):
        self.prefs_path = "/tmp/fake-xplane/Output/preferences/X-Plane.prf"
        self.datarefs: dict = {}
        self.writes: list[tuple[str, object]] = []   # every dataref write, in order
        self.commands: dict = {}
        self.menus: dict = {}
        self.widgets: dict = {}
        self.windows: dict = {}
        self.flight_loops: dict = {}
        self.features: dict = {}
        self.log: list[str] = []
        self._ids = itertools.count(1)
        self.keyboard_focus = None

    def run_flight_loops(self, n: int = 1, dt: float = 1.0) -> None:
        """Run every scheduled flight loop n times, like X-Plane would."""
        for i in range(n):
            for loop in list(self.flight_loops.values()):
                if loop["interval"] != 0:
                    loop["callback"](dt, dt, i, loop["refcon"])

    def send_widget_message(self, widget: int, message, param1=0, param2=0) -> int:
        """Deliver a widget message like X-Plane: to the widget's callbacks, then up to its parents
        until one of them handles it (returns 1)."""
        while widget:
            for callback in list(self.widgets[widget]["callbacks"]):
                if callback(message, widget, param1, param2):
                    return 1
            widget = self.widgets[widget]["container"]
        return 0


sim = Sim()


# ---- DataRef (XPPython3.utils.datarefs) ----
class DataRef:
    def __init__(self, name: str, default=0.0):
        self.dref = name
        sim.datarefs.setdefault(name, default)

    @property
    def value(self):
        return sim.datarefs[self.dref]

    @value.setter
    def value(self, v):
        sim.datarefs[self.dref] = v
        sim.writes.append((self.dref, v))


def find_dataref(name: str) -> DataRef:
    return DataRef(name)


def create_dataref(name: str, dtype: str = "float", *args, **kwargs) -> DataRef:
    return DataRef(name, "" if dtype == "string" else 0)


def create_command(name, description, callback, **kw):
    sim.commands[name] = callback
    return name


# ---- plain xp.* functions the plugin uses ----
def log(msg): sim.log.append(str(msg))
def getPrefsPath(): return sim.prefs_path
def enableFeature(name, enable=1): sim.features[name] = enable
def getFontDimensions(font): return 8, 12, 0
def measureString(font, text): return 8 * len(text)

# flight loops
def createFlightLoop(callback, phase=1, refCon=None):
    lid = next(sim._ids)
    sim.flight_loops[lid] = {"callback": callback, "interval": 0, "refcon": refCon}
    return lid
def scheduleFlightLoop(lid, interval=-1, relativeToNow=1): sim.flight_loops[lid]["interval"] = interval
def destroyFlightLoop(lid): sim.flight_loops.pop(lid, None)

# menus
def createMenu(name, parentMenu=None, parentItem=0, handler=None, refCon=None):
    mid = next(sim._ids); sim.menus[mid] = {"name": name, "items": [], "handler": handler}; return mid
def appendMenuItem(menu, name, refCon=None):
    sim.menus[menu]["items"].append((name, refCon)); return len(sim.menus[menu]["items"]) - 1
def destroyMenu(menu): sim.menus.pop(menu, None)

# widgets: a dict per widget, enough state for the plugin's show/hide/property logic
def createWidget(left, top, right, bottom, visible, descriptor, isRoot, container, widgetClass):
    wid = next(sim._ids)
    sim.widgets[wid] = {"geo": [left, top, right, bottom], "visible": bool(visible), "desc": descriptor,
                        "props": {}, "callbacks": [], "class": widgetClass, "container": container}
    return wid
def destroyWidget(w, destroyChildren=1):
    doomed = [w] + [c for c, d in sim.widgets.items() if destroyChildren and d["container"] == w]
    for c in doomed:
        sim.widgets.pop(c, None)
    sim.windows.pop(w, None)
def showWidget(w): sim.widgets[w]["visible"] = True
def hideWidget(w): sim.widgets[w]["visible"] = False
def isWidgetVisible(w): return sim.widgets[w]["visible"]
def setWidgetDescriptor(w, text): sim.widgets[w]["desc"] = text
def getWidgetDescriptor(w, *a): return sim.widgets[w]["desc"]
def setWidgetProperty(w, prop, value): sim.widgets[w]["props"][prop] = value
def getWidgetProperty(w, prop, exists=None): return sim.widgets[w]["props"].get(prop, 0)
def getWidgetGeometry(w): return tuple(sim.widgets[w]["geo"])
def addWidgetCallback(w, cb): sim.widgets[w]["callbacks"].append(cb)
def setKeyboardFocus(w): sim.keyboard_focus = w

# the window under a widget (popout, title, visibility)
def getWidgetUnderlyingWindow(w):
    sim.windows.setdefault(w, {"visible": True, "popped_out": False, "title": ""})
    return w
def setWindowTitle(window, title): sim.windows[window]["title"] = title
def getWindowIsVisible(window): return sim.windows[window]["visible"]
def setWindowIsVisible(window, visible): sim.windows[window]["visible"] = bool(visible)
def windowIsPoppedOut(window): return sim.windows[window]["popped_out"]
def setWindowPositioningMode(window, mode, monitor=-1):
    sim.windows[window]["popped_out"] = mode == __getattr__("WindowPopOut")


def install() -> types.ModuleType:
    """Register this module as `xp` and the XPPython3.utils.* helpers in sys.modules."""
    me = sys.modules[__name__]
    sys.modules["xp"] = me
    pkg = types.ModuleType("XPPython3"); utils = types.ModuleType("XPPython3.utils")
    drefs = types.ModuleType("XPPython3.utils.datarefs")
    drefs.DataRef, drefs.find_dataref, drefs.create_dataref = DataRef, find_dataref, create_dataref
    cmds = types.ModuleType("XPPython3.utils.commands"); cmds.create_command = create_command
    pkg.utils, utils.datarefs, utils.commands = utils, drefs, cmds
    sys.modules.update({"XPPython3": pkg, "XPPython3.utils": utils,
                        "XPPython3.utils.datarefs": drefs, "XPPython3.utils.commands": cmds})
    return me


def uninstall() -> None:
    for name in ("xp", "XPPython3", "XPPython3.utils", "XPPython3.utils.datarefs", "XPPython3.utils.commands"):
        sys.modules.pop(name, None)
