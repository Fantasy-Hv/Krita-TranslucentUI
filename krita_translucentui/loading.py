"""A tooltip-style text notice during native welcome-page file loading."""
try:
    from PyQt5.QtCore import QObject, QEvent, Qt, QPoint
    from PyQt5.QtGui import QPainter
    from PyQt5.QtWidgets import QApplication, QWidget, QAbstractItemView
except ImportError:
    from PyQt6.QtCore import QObject, QEvent, Qt, QPoint
    from PyQt6.QtGui import QPainter
    from PyQt6.QtWidgets import QApplication, QWidget, QAbstractItemView

from .combo import isdeleted
from .palette import ROLE
from .tooltips import TooltipLabel


class WelcomeLoading(QObject):
    def __init__(self, parent):
        super().__init__(parent)
        self._panels = {}
        self._owners = {}
        self._recent_frames = {}
        self._palette = QApplication.palette()
        self._border = self._palette.color(ROLE.WindowText)
        self._radius = 8.0
        QApplication.instance().installEventFilter(self)

    def configure(self, palette, border, radius):
        self._palette = palette
        self._border = border
        self._radius = radius
        for panel in list(self._panels.values()):
            if not isdeleted(panel):
                panel.configure(palette, border, radius)

    @staticmethod
    def _welcome(widget):
        current = widget.parentWidget()
        while current is not None:
            if current.inherits('KisWelcomePageWidget'):
                return current
            current = current.parentWidget()
        return None

    def eventFilter(self, widget, event):
        if not isinstance(widget, QWidget):
            return False
        # Capture the existing native click feedback before clicked() enters
        # openDocument and its loading transition. No delegate/model changes.
        if (event.type() == QEvent.Type.MouseButtonRelease
                and event.button() == Qt.MouseButton.LeftButton):
            view = widget.parentWidget()
            if (isinstance(view, QAbstractItemView) and widget is view.viewport()
                    and view.objectName() == 'recentDocumentsListView'
                    and view.isEnabled() and self._welcome(view) is not None
                    and view.indexAt(event.pos()).isValid()):
                frame = widget.grab()
                if not frame.isNull():
                    self._recent_frames[id(widget)] = {
                        'viewport': widget, 'window': view.window(),
                        'frame': frame, 'active': False,
                    }
        if event.type() == QEvent.Type.Paint:
            saved = self._recent_frames.get(id(widget))
            if saved is not None and saved['active']:
                # Repaint the preserved native frame, not another translucent
                # item pass over the loading-transition background.
                painter = QPainter(widget)
                painter.setClipRegion(event.region())
                painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
                painter.drawPixmap(0, 0, saved['frame'])
                painter.end()
                return True
        if event.type() == QEvent.Type.EnabledChange and widget.objectName() == 'dropAreaIndicator':
            welcome = self._welcome(widget)
            if welcome is not None:
                if widget.isEnabled():
                    self.hide_for_window(self._owners.get(id(welcome), widget.window()))
                elif welcome.isVisible():
                    window = widget.window()
                    self._owners[id(welcome)] = window
                    for saved in self._recent_frames.values():
                        if saved['window'] is window:
                            saved['active'] = True
                    self._show(window)
        elif event.type() == QEvent.Type.Hide:
            # Successful opening hides the welcome page; its disabled drop
            # frame may not emit another EnabledChange in that transition.
            window = self._owners.pop(id(widget), None)
            if window is not None:
                self.hide_for_window(window)
            elif id(widget) in self._panels:
                self.hide_for_window(widget)
        elif event.type() == QEvent.Type.Resize and id(widget) in self._panels:
            self._position(widget, self._panels[id(widget)])
        return False

    @staticmethod
    def _position(window, panel):
        panel.setMaximumWidth(max(1, window.width() - 32))
        panel.adjustSize()
        position = QPoint(max(0, (window.width() - panel.width()) // 2),
                          max(0, (window.height() - panel.height()) // 2))
        panel.move(window.mapToGlobal(position))

    def _forget_window(self, key):
        self._panels.pop(key, None)
        self._recent_frames = {viewport: saved for viewport, saved in self._recent_frames.items()
                               if id(saved['window']) != key}
        self._owners = {owner: window for owner, window in self._owners.items()
                        if id(window) != key}

    def _show(self, window):
        key = id(window)
        panel = self._panels.get(key)
        if panel is None or isdeleted(panel):
            # Keep the notice in its own tooltip surface. A child overlay
            # forces the disabled recent-file viewport to repaint underneath.
            # It shares tooltip painting without touching list delegates,
            # palettes, selection modes or model state.
            panel = TooltipLabel()
            panel.setParent(window, Qt.WindowType.ToolTip
                            | Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.WindowDoesNotAcceptFocus)
            panel.setObjectName('translucentui_loading_notice')
            panel.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            panel.setText('正在打开文件…')
            self._panels[key] = panel
            window.destroyed.connect(lambda _=None, key=key: self._forget_window(key))
        panel.configure(self._palette, self._border, self._radius)
        self._position(window, panel)
        panel.show()
        panel.raise_()
        panel.repaint()

    def hide_for_window(self, window, *_):
        if window is None:
            return
        key = id(window)
        panel = self._panels.get(key)
        for viewport_key, saved in list(self._recent_frames.items()):
            if id(saved['window']) == key:
                self._recent_frames.pop(viewport_key, None)
                viewport = saved['viewport']
                if not isdeleted(viewport):
                    viewport.update()
        self._owners = {owner: owner_window for owner, owner_window in self._owners.items()
                        if id(owner_window) != key}
        if panel is not None and not isdeleted(panel):
            panel.hide()

    def stop(self):
        QApplication.instance().removeEventFilter(self)
        for panel in list(self._panels.values()):
            if not isdeleted(panel):
                panel.hide()
                panel.deleteLater()
        self._panels.clear()
        self._owners.clear()
        for saved in self._recent_frames.values():
            if not isdeleted(saved['viewport']):
                saved['viewport'].update()
        self._recent_frames.clear()
