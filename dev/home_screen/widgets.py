"""
The floor plan's clickable widgets: ``AreaButton`` (a station, area or rack) and ``IconButton`` (with its
status dot), the menus they show (groups as sub-menus with "Open All", screens with the TabDock options,
commands marked ↗, a status glyph on each entry that has status PVs), and the icons, by the names floorplan.yaml
uses.
"""

import functools
import logging
from pathlib import Path

from pydm.utilities import IconFont
from qtpy.QtCore import QEvent, QPoint, QRect, QRectF, QSize, Qt
from qtpy.QtGui import QBrush, QColor, QIcon, QMouseEvent, QPainter, QPen
from qtpy.QtSvg import QSvgRenderer
from qtpy.QtWidgets import QAction, QMenu, QPushButton, QSizePolicy, QToolButton, QToolTip, QWidget

import pcdswidgets
from pcdswidgets.common.dock.tab_dock import TabDock
from pcdswidgets.common.tools.alarm_summary_led import AlarmLevel, AlarmSummaryLED
from pcdswidgets.icons import glyphs

from .openers import Opener

logger = logging.getLogger(__name__)

# Styles

# Area buttons: hover / pressed overlay and hover border
HOVER_FILL = QColor(20, 140, 210, 40)
PRESSED_FILL = QColor(20, 140, 210, 90)
HOVER_BORDER = QColor(20, 140, 210, 200)

# Icons

# Shipped with the installed pcdswidgets package
SMARACT_ICON = Path(pcdswidgets.__file__).resolve().parent / "icons" / "smaract_tip_tilt_qt_icon.png"

ifont = IconFont()

# icon name in floorplan.yaml -> FontAwesome name, for the ones that are not literal FontAwesome names
FA_ALIASES = {
    "thermometer": "thermometer-half",
    "pdu": "plug",
    "btps": "shield-alt",
    "spectrometer": "wave-square",
    "elliptec": "sync-alt",
    "power-meter": "tachometer-alt",
    "wavefront": "bullseye",
    "external": "external-link-alt",
}


@functools.lru_cache(maxsize=None)
def make_icon(name: str) -> QIcon:
    """Icons that match the screens they open: the same glyphs pcdswidgets uses for those widgets."""
    if name == "smaract" and SMARACT_ICON.is_file():
        return QIcon(str(SMARACT_ICON))
    if name == "shutter":
        return shutter_icon()
    return ifont.icon(FA_ALIASES.get(name, name))


_SHUTTER_ICON = None


def shutter_icon() -> QIcon:
    """Render pcdswidgets' FastShutterSymbolIcon into a QIcon."""
    global _SHUTTER_ICON
    if _SHUTTER_ICON is None:
        try:
            from pcdswidgets.symbols.valves import FastShutterSymbolIcon

            symbol = FastShutterSymbolIcon()
            symbol.brush = QBrush(QColor(90, 90, 90))
            symbol.resize(32, 32)
            _SHUTTER_ICON = QIcon(symbol.grab())
            symbol.deleteLater()
        except Exception:
            logger.debug("Falling back to a FontAwesome shutter icon", exc_info=True)
            _SHUTTER_ICON = ifont.icon("door-closed")
    return _SHUTTER_ICON


# Menus

# Menu entry status glyphs (AlarmSummaryLED's, one shape per level): size, and the room kept for them. The room is
# the entry's shortcut column (the text after a tab, here an em space), which QMenu and every Qt style size and
# right-align, stylesheet or not.
MENU_GLYPH_SIZE = 14
MENU_GLYPH_ROOM = "\t\u2003"
MENU_GLYPHS = {
    AlarmLevel.NO_ALARM: glyphs.OK,
    AlarmLevel.MINOR: glyphs.WARNING,
    AlarmLevel.MAJOR: glyphs.ERROR,
    AlarmLevel.INVALID: glyphs.INVALID,
    AlarmLevel.DISCONNECTED: glyphs.DISCONNECTED,
}


@functools.lru_cache(maxsize=None)
def glyph_renderer(level: AlarmLevel) -> QSvgRenderer:
    return QSvgRenderer(MENU_GLYPHS[level])


class ClickableSubmenuMenu(QMenu):
    """
    A QMenu where clicking a sub-menu entry runs its default action (opens it in the dock), with a status glyph on
    each entry added with ``add_status``. The glyphs show the levels of the button's status PVs (``alarms``,
    shared with its sub-menus), so opening a menu connects no PVs.
    """

    def __init__(self, *args, alarms: AlarmSummaryLED | None = None):
        super().__init__(*args)
        self.alarms = alarms if alarms is not None else getattr(self.parent(), "alarms", None)
        self.watched = set(self.alarms.readAlarmChannels()) if self.alarms is not None else set()
        self.status_channels: dict[QAction, list[str]] = {}
        # Every PV shown on one of this menu's entries
        self.shown: set[str] = set()
        if self.alarms is not None:
            self.alarms.pvAlarmChanged.connect(self.pv_alarm_changed)

    def pv_alarm_changed(self, address: str, level: int):
        """Repaint, live while the menu is open, when a PV shown on one of its entries changes level."""
        if address in self.shown:
            self.update()

    def worst_alarm(self, channels: list[str]) -> AlarmLevel | None:
        """The worst level of those of ``channels`` the button watches; None if it watches none of them."""
        return max((self.alarms.alarm_for(ch) for ch in channels if ch in self.watched), default=None)

    def add_status(self, action: QAction, opener: Opener):
        """Show the worst alarm of everything ``opener`` watches on its entry, if the button watches any of it."""
        channels = opener.all_channels()
        if self.worst_alarm(channels) is None:
            return
        self.status_channels[action] = channels
        self.shown.update(channels)
        action.setText(action.text() + MENU_GLYPH_ROOM)

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.status_channels:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        # The glyph sits in the shortcut column, right of the text and left of the sub-menu arrow
        right_margin = self.style().pixelMetric(self.style().PM_MenuHMargin, None, self) + 26
        for action, channels in self.status_channels.items():
            level = self.worst_alarm(channels)
            rect = self.actionGeometry(action)
            if level is None or not rect.intersects(event.rect()):
                continue
            x = rect.right() - right_margin - MENU_GLYPH_SIZE
            y = rect.center().y() - MENU_GLYPH_SIZE / 2
            glyph_renderer(level).render(painter, QRectF(x, y, MENU_GLYPH_SIZE, MENU_GLYPH_SIZE))

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore
        if event.button() == Qt.LeftButton:
            action = self.actionAt(event.pos())
            submenu = action.menu() if action is not None else None
            default = submenu.defaultAction() if submenu is not None else None
            if default is not None:
                default.trigger()
                self.close()
                return
        super().mousePressEvent(event)


def fill_menu(menu: ClickableSubmenuMenu, openers: list[Opener]):
    """Add openers to a menu: groups become sub-menus, screens get the TabDock options."""
    for opener in openers:
        if opener.children:
            add_group_menu(menu, opener)
        elif opener.dockable:
            add_dockable_menu(menu, opener)
        elif opener.command:
            action = menu.addAction(opener.title + " ↗")
            if opener.icon:
                action.setIcon(make_icon(opener.icon))
            action.setToolTip(opener.tooltip)
            action.triggered.connect(lambda _=False, o=opener: o.run())
            menu.add_status(action, opener)
        else:
            menu.addAction(opener.title).setEnabled(False)
    menu.setToolTipsVisible(True)


def add_group_menu(menu: ClickableSubmenuMenu, opener: Opener):
    """A sub-menu for a group, with "Open All" at the top when there are several screens."""
    sub = ClickableSubmenuMenu(opener.title, menu)
    if opener.icon:
        sub.setIcon(make_icon(opener.icon))
    dockable = [leaf for leaf in opener.leaves() if leaf.dockable]
    if len(dockable) > 1 and TabDock.dock_exists():
        many = ClickableSubmenuMenu("Open All", sub)
        TabDock.add_many_to_dock_user_menu(
            widget_list=lambda d=dockable: [leaf.build() for leaf in d],
            title_list=[leaf.title for leaf in dockable],
            menu=many,
        )
        sub.addMenu(many)
        sub.addSeparator()
    fill_menu(sub, opener.children)
    menu.add_status(menu.addMenu(sub), opener)


def add_dockable_menu(menu: ClickableSubmenuMenu, opener: Opener):
    """A sub-menu with the TabDock options for one screen. Clicking the entry itself opens it in the dock."""
    sub = ClickableSubmenuMenu(opener.title, menu)
    if opener.icon:
        sub.setIcon(make_icon(opener.icon))
    if opener.tooltip:
        sub.setToolTip(opener.tooltip)
    if TabDock.dock_exists():
        TabDock.add_to_dock_user_menu(widget=opener.build, title=opener.title, menu=sub)
    else:
        sub.addAction("Open in New Window").triggered.connect(lambda _=False, o=opener: show_floating(o))
    sub.setDefaultAction(sub.actions()[0])
    menu.add_status(menu.addMenu(sub), opener)


def show_floating(opener: Opener):
    """Open a screen as its own window, for when there is no TabDock."""
    widget = opener.build()
    widget.setWindowTitle(opener.title)
    TabDock.show_widget_at_cursor(widget)


# Buttons


class OpenerButtonMixin:
    """Mouse handling shared by the area buttons and the icon buttons."""

    openers: list[Opener]
    menu_title: str = ""
    # What the menu's status dots show (the button's status), or None for no dots
    alarms: AlarmSummaryLED | None = None

    def single(self) -> Opener | None:
        """The one thing a plain click opens, or None if a click should show a menu."""
        leaves = self.openers[0].leaves() if len(self.openers) == 1 else self.openers
        if len(leaves) == 1 and not leaves[0].children:
            return leaves[0]
        return None

    def build_menu(self) -> ClickableSubmenuMenu:
        menu = ClickableSubmenuMenu(self, alarms=self.alarms)
        if self.menu_title:
            menu.addSection(self.menu_title)
        openers = self.openers
        if len(openers) == 1 and openers[0].children:
            openers = openers[0].children
        fill_menu(menu, openers)
        return menu

    def handle_click(self, button: Qt.MouseButton, global_pos: QPoint):
        if not self.openers:
            return
        target = self.single()
        if target is not None and target.dockable:
            if not TabDock.dock_exists():
                show_floating(target)
            elif button == Qt.RightButton:
                TabDock.add_to_dock_user_menu(widget=target.build, title=target.title, pos=global_pos)
            else:
                TabDock.add_to_dock_user_keybinds(widget=target.build, title=target.title)
        elif target is not None and target.command and button == Qt.LeftButton:
            target.run()
        else:
            menu = self.build_menu()
            menu.exec_(global_pos)
            menu.deleteLater()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # type: ignore
        if event.button() in (Qt.LeftButton, Qt.RightButton) and self.rect().contains(event.pos()):
            self.setDown(False)
            self.handle_click(event.button(), event.globalPos())
            return
        super().mouseReleaseEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore
        if event.button() == Qt.RightButton:
            return
        super().mousePressEvent(event)


class AreaButton(OpenerButtonMixin, QPushButton):
    """A drawn area (a station, an area such as the BTS, a rack): colored box with its label centered or at the top."""

    def __init__(
        self,
        name: str,
        openers: list[Opener],
        tooltip: str = "",
        color: str = "#ffffff",
        border: str = "#595959",
        inactive: str | None = None,
        label_size: float = 0.04,
        label_top: bool = False,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setObjectName(name.replace(" ", "_"))
        self.openers = openers
        self.menu_title = name
        self.label = name
        self.badge: QIcon | None = None
        # Stations and racks with nothing to open are greyed out; areas always keep their color
        greyed = bool(inactive) and not openers
        self.color = QColor(inactive if greyed else color)
        self.border = QColor(border)
        self.text_color = QColor(90, 90, 90) if greyed else QColor(0, 0, 0)
        # label height as a fraction of the drawing height, so text scales with the drawing
        self.label_size = label_size
        # Labels at the top (MODS stations) leave the rest of the area for icons
        self.label_top = label_top
        self.drawing_height = 600
        self.setCursor(Qt.PointingHandCursor if openers else Qt.ArrowCursor)
        self.setToolTip(tooltip or name)
        self.setFocusPolicy(Qt.NoFocus)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        # Areas show no status dot, but watch their devices' status PVs for the dots in their menu
        channels = [ch for opener in openers for ch in opener.all_channels()]
        if channels:
            self.alarms = AlarmSummaryLED(parent=self)
            self.alarms.hide()
            self.alarms.setAlarmChannels(channels)

    def enterEvent(self, event):
        super().enterEvent(event)
        self.update()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = self.rect()
        painter.fillRect(rect, self.color)
        hovered = self.openers and self.underMouse()
        if hovered:
            painter.fillRect(rect, PRESSED_FILL if self.isDown() else HOVER_FILL)
        pen = QPen(HOVER_BORDER, 2) if hovered else QPen(self.border, 1)
        painter.setPen(pen)
        # Lines are centered on their coordinates; inset by half the pen so the outline covers whole pixels
        half = pen.widthF() / 2
        painter.drawRect(QRectF(rect).adjusted(half, half, -half, -half))
        font = painter.font()
        font.setPixelSize(max(7, round(self.drawing_height * self.label_size)))
        painter.setFont(font)
        painter.setPen(self.text_color)
        if self.label_top:
            painter.drawText(rect.adjusted(0, font.pixelSize() // 3, 0, 0), Qt.AlignHCenter | Qt.AlignTop, self.label)
        else:
            painter.drawText(rect, Qt.AlignCenter, self.label)
        if self.badge is not None:
            size = max(8, min(self.width(), self.height()) // 4)
            self.badge.paint(painter, QRect(self.width() - size - 3, self.height() - size - 3, size, size))


class IconButton(OpenerButtonMixin, QToolButton):
    """A small labeled icon placed on the floor plan, with an optional status glyph."""

    icon_size = 22
    status_size = 12
    # Below this drawing scale the label is dropped and only the icon is shown
    label_min_scale = 0.75

    def __init__(
        self, label: str, icon: QIcon, openers: list[Opener], status: bool = True, parent: QWidget | None = None
    ):
        super().__init__(parent)
        self.openers = openers
        self.menu_title = label
        self.setIcon(icon)
        self.setIconSize(QSize(self.icon_size, self.icon_size))
        self.setText(label)
        self.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self._style_key: tuple[int, bool, int] | None = None
        self.set_scale(1.0)
        names = [leaf.title for leaf in self.all_leaves()]
        self.setToolTip(f"{label}\n" + "\n".join(names[:12]) + ("\n..." if len(names) > 12 else ""))
        self.status = None
        channels = [ch for opener in openers for ch in opener.all_channels()]
        if status and channels:
            self.status = AlarmSummaryLED(parent=self)
            # The smallest size at which every glyph stays readable
            self.status.setFixedSize(self.status_size, self.status_size)
            self.status.setAttribute(Qt.WA_TransparentForMouseEvents)
            self.status.setAlarmChannels(channels)
        # The menu's status glyphs show the icon's status PVs (none with ``status: false``)
        self.alarms = self.status
        self.adjustSize()

    def all_leaves(self) -> list[Opener]:
        return [leaf for opener in self.openers for leaf in opener.leaves()]

    def event(self, event):
        # The status glyph is transparent to the mouse, so its alarm details are shown in the icon's tooltip
        if event.type() == QEvent.ToolTip and self.status is not None and self.status.level != AlarmLevel.NO_ALARM:
            QToolTip.showText(event.globalPos(), f"{self.toolTip()}\n\n{self.status.summary_text()}", self)
            return True
        return super().event(event)

    def set_scale(self, scale: float):
        """Shrink with the floor plan so icons don't pile up on small windows."""
        size = max(12, min(28, round(self.icon_size * scale)))
        show_label = scale >= self.label_min_scale
        font_pt = max(6, round(8 * min(scale, 1.2)))
        # Restyling re-polishes the widget, so skip it when nothing visible changes (most resize events)
        if self._style_key == (size, show_label, font_pt):
            return
        self._style_key = (size, show_label, font_pt)
        self.setIconSize(QSize(size, size))
        self.setToolButtonStyle(Qt.ToolButtonTextUnderIcon if show_label else Qt.ToolButtonIconOnly)
        self.setStyleSheet(
            "QToolButton { background: rgba(255, 255, 255, 215); border: 1px solid rgb(120, 120, 120);"
            f" border-radius: 4px; font-size: {font_pt}pt; padding: 1px; }}"
            "QToolButton:hover { border: 2px solid rgba(20, 140, 210, 220); }"
        )
        self.ensurePolished()
        self.updateGeometry()

    def sizeHint(self) -> QSize:
        if self.toolButtonStyle() == Qt.ToolButtonIconOnly:
            # The style's hint lags behind stylesheet changes; a square around the icon is what we want anyway
            side = self.iconSize().width() + 14
            return QSize(side, side)
        return super().sizeHint()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.status is not None:
            self.status.move(self.width() - self.status_size - 1, 1)
