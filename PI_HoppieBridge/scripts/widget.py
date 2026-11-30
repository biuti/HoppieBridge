"""X-Plane widget windows. Pure UI: state and decisions live in PI_HoppieBridge.py."""

from . import __version__, xp

FONT = xp.Font_Proportional if xp else None
FONT_WIDTH, FONT_HEIGHT = xp.getFontDimensions(FONT)[:2] if xp else (10, 10)

MONITOR_WIDTH = 300
MONITOR_HEIGHT = 420


def wrap_lines(text: str, width: int, measure=None) -> list[str]:
    """Split text in lines that fit width pixels. Paragraphs (line breaks) are kept."""
    measure = measure or (lambda s: xp.measureString(FONT, s))
    result: list[str] = []
    for paragraph in text.splitlines():
        result.append('')
        for word in paragraph.split(' '):
            if measure(f"{result[-1]} {word}") < width:
                result[-1] = f"{result[-1]} {word}" if result[-1] else word
            else:
                result.append(word)
    return result


class FloatingWidget:

    LINE = FONT_HEIGHT + 4
    WIDTH = 240
    HEIGHT = 320
    MARGIN = 10
    HEADER = 16

    def __init__(self, title: str, x: int, y: int, width: int = WIDTH, height: int = HEIGHT) -> None:
        # main window internal margins
        self.left = x + self.MARGIN
        self.top = y - self.HEADER
        self.right = x + width - self.MARGIN
        self.bottom = y - height + self.MARGIN

        self.info_line: int | None = None
        self.content_subwindow: int | None = None
        self.content_title: int | None = None
        self.content_lines: list[int] = []

        # main widget
        self.widget = xp.createWidget(
            x, y, x + width, y - height,
            1, title, 1, 0, xp.WidgetClass_MainWindow
        )
        xp.setWidgetProperty(self.widget, xp.Property_MainWindowHasCloseBoxes, 1)
        xp.setWidgetProperty(self.widget, xp.Property_MainWindowType, xp.MainWindowStyle_Translucent)

        # window popout button
        self.popout_button = xp.createWidget(
            self.right - FONT_WIDTH, self.top, self.right, self.top - FONT_HEIGHT,
            1, "", 0, self.widget, xp.WidgetClass_Button
        )
        xp.setWidgetProperty(self.popout_button, xp.Property_ButtonType, xp.LittleUpArrow)

        # underlying window
        self.window = xp.getWidgetUnderlyingWindow(self.widget)
        xp.setWindowTitle(self.window, title)

        self.top -= 26

    # ---- geometry -------------------------------------------------------------------

    @classmethod
    def cr(cls) -> int:
        return cls.LINE + cls.MARGIN

    @property
    def content_width(self) -> int:
        left, _, right, _ = self.get_subwindow_margins()
        return right - left

    def get_height(self, lines: int | None = None) -> int:
        return self.LINE * lines + 2 * self.MARGIN if lines else self.top - self.bottom

    def get_subwindow_margins(self, lines: int | None = None) -> tuple[int, int, int, int]:
        height = self.get_height(lines)
        return self.left + self.MARGIN, self.top - self.MARGIN, self.right - self.MARGIN, self.top - height + self.MARGIN

    # ---- building blocks ------------------------------------------------------------

    def add_info_line(self) -> None:
        if self.info_line:
            return
        self.info_line = xp.createWidget(
            self.left, self.top, self.right, self.top - self.LINE,
            1, "", 0, self.widget, xp.WidgetClass_Caption
        )
        xp.setWidgetProperty(self.info_line, xp.Property_CaptionLit, 1)
        self.top -= self.cr()

    def add_subwindow(self, lines: int | None = None) -> int:
        height = self.get_height(lines)
        return xp.createWidget(
            self.left, self.top, self.right, self.top - height,
            1, "", 0, self.widget, xp.WidgetClass_SubWindow
        )

    def add_content_widget(self, title: str = "", lines: int | None = None) -> None:
        self.content_subwindow = self.add_subwindow(lines=lines)
        left, top, right, bottom = self.get_subwindow_margins()
        if title:
            self.content_title = xp.createWidget(
                left, top, right, top - self.LINE,
                1, title, 0, self.widget, xp.WidgetClass_Caption
            )
            top -= self.cr()
        while top > bottom:
            self.content_lines.append(xp.createWidget(
                left, top, right, top - self.LINE,
                1, '--', 0, self.widget, xp.WidgetClass_Caption
            ))
            top -= self.LINE

    # ---- content --------------------------------------------------------------------

    def _content_widgets(self) -> list[int]:
        title = [self.content_title] if self.content_title else []
        return [self.content_subwindow, *title, *self.content_lines]

    def show_content_widget(self) -> None:
        if not xp.isWidgetVisible(self.content_subwindow):
            for w in self._content_widgets():
                xp.showWidget(w)

    def hide_content_widget(self) -> None:
        if xp.isWidgetVisible(self.content_subwindow):
            for w in self._content_widgets():
                xp.hideWidget(w)

    def check_content_widget(self, lines: list[str]) -> None:
        """Update only the lines that changed (lines beyond the window are dropped)"""
        for widget, text in zip(self.content_lines, lines):
            self.check_descriptor(widget, text)

    def clear_content_widget(self) -> None:
        for widget in self.content_lines:
            xp.setWidgetDescriptor(widget, "--")

    def check_info_line(self, message: str) -> None:
        self.check_descriptor(self.info_line, message, show=False)

    @staticmethod
    def check_descriptor(widget: int, text: str, show: bool = False) -> None:
        if xp.getWidgetDescriptor(widget) != text:
            xp.setWidgetDescriptor(widget, text)
        if show and not xp.isWidgetVisible(widget):
            xp.showWidget(widget)

    # ---- window ---------------------------------------------------------------------

    def switch_window_position(self) -> None:
        if xp.windowIsPoppedOut(self.window):
            xp.setWindowPositioningMode(self.window, xp.WindowPositionFree)
            xp.setWidgetProperty(self.popout_button, xp.Property_ButtonType, xp.LittleUpArrow)
            xp.setWidgetProperty(self.widget, xp.Property_MainWindowHasCloseBoxes, 1)
        else:
            xp.setWindowPositioningMode(self.window, xp.WindowPopOut)
            xp.setWidgetProperty(self.popout_button, xp.Property_ButtonType, xp.LittleDownArrow)
            xp.setWidgetProperty(self.widget, xp.Property_MainWindowHasCloseBoxes, 0)

    def set_window_visible(self) -> None:
        if not xp.getWindowIsVisible(self.window):
            xp.setWidgetProperty(self.widget, xp.Property_MainWindowHasCloseBoxes, 1)
            xp.setWindowIsVisible(self.window, 1)

    def hide_window(self) -> None:
        xp.setWindowIsVisible(self.window, 0)

    def toggle_window(self) -> None:
        if xp.getWindowIsVisible(self.window):
            self.hide_window()
        else:
            self.set_window_visible()

    def destroy(self) -> None:
        xp.destroyWidget(self.widget, 1)


class MonitorWindow(FloatingWidget):
    """Server selection, logon, info line, latest message received"""

    def __init__(self, x: int, y: int, server: str, logon: str) -> None:
        super().__init__(f"HoppieBridge v{__version__}", x, y, width=MONITOR_WIDTH, height=MONITOR_HEIGHT)

        # server and logon sub window
        self.add_subwindow(lines=6)
        left, top, right, bottom = self.get_subwindow_margins(lines=6)
        check = 30
        xp.createWidget(left, top, left + 90, top - self.LINE, 1, 'SERVER:', 0, self.widget, xp.WidgetClass_Caption)
        top -= self.cr()
        xp.createWidget(left, top, left + 40, top - self.LINE, 1, 'HOPPIE', 0, self.widget, xp.WidgetClass_Caption)
        hoppie = xp.createWidget(
            left + 50, top, left + 50 + check, top - self.LINE, 1, '', 0, self.widget, xp.WidgetClass_Button)
        xp.createWidget(
            right - check - 100, top, right - check - 10, top - self.LINE,
            1, 'SAYINTENTIONS', 0, self.widget, xp.WidgetClass_Caption)
        sayintentions = xp.createWidget(
            right - check, top, right, top - self.LINE, 1, '', 0, self.widget, xp.WidgetClass_Button)
        self.server_buttons = {hoppie: 'hoppie', sayintentions: 'sayintentions'}
        for button in self.server_buttons:
            xp.setWidgetProperty(button, xp.Property_ButtonBehavior, xp.ButtonBehaviorRadioButton)

        top -= self.cr()
        xp.createWidget(left, top, left + 80, top - self.LINE, 1, 'LOGON:', 0, self.widget, xp.WidgetClass_Caption)
        top -= self.cr()
        field_right = right - 80
        self.logon_input = xp.createWidget(
            left, top, field_right, bottom, 1, "", 0, self.widget, xp.WidgetClass_TextField)
        xp.setWidgetProperty(self.logon_input, xp.Property_MaxCharacters, 24)
        self.logon_caption = xp.createWidget(
            left, top, field_right, bottom, 1, "", 0, self.widget, xp.WidgetClass_Caption)
        self.save_button = xp.createWidget(
            field_right + 10, top, right, bottom, 1, "SAVE", 0, self.widget, xp.WidgetClass_Button)
        self.edit_button = xp.createWidget(
            field_right + 10, top, right, bottom, 1, "CHANGE", 0, self.widget, xp.WidgetClass_Button)
        self.top = bottom - self.cr()

        self.add_info_line()
        self.add_content_widget(title='Messages:')
        self.setup_widget(server, logon)

    def select_server(self, button: int) -> str:
        """The two server buttons behave as radio buttons: returns the server now selected"""
        server = self.server_buttons[button]
        for b, name in self.server_buttons.items():
            xp.setWidgetProperty(b, xp.Property_ButtonState, int(name == server))
        return server

    def setup_widget(self, server: str, logon: str | None = None) -> None:
        """Logon given: show it masked with the CHANGE button, otherwise the input field with SAVE"""
        for button, name in self.server_buttons.items():
            xp.setWidgetProperty(button, xp.Property_ButtonState, int(name == server))
        if logon:
            xp.hideWidget(self.logon_input)
            xp.hideWidget(self.save_button)
            xp.setWidgetDescriptor(self.logon_caption, f"***{logon[-4:]}")
            xp.showWidget(self.logon_caption)
            xp.showWidget(self.edit_button)
        else:
            xp.hideWidget(self.logon_caption)
            xp.hideWidget(self.edit_button)
            xp.showWidget(self.logon_input)
            xp.showWidget(self.save_button)
            xp.setKeyboardFocus(self.logon_input)

    def show_message(self, message: dict) -> None:
        """One '- key: value' entry per message field, wrapped to the window width"""
        width = self.content_width - 2 * self.MARGIN
        lines: list[str] = []
        for key, value in message.items():
            for paragraph in f"{key}: {value}".splitlines():
                wrapped = wrap_lines(paragraph, width)
                wrapped[0] = f"- {wrapped[0]}"
                lines.extend(wrapped)
        self.clear_content_widget()
        self.check_content_widget(lines)
        self.show_content_widget()
