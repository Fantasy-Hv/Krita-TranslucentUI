"""Plain/rich-text hover tips with an explicitly alpha-painted window."""
try:
    from PyQt5.QtCore import QObject, QEvent, Qt, QTimer, QPoint, QRectF
    from PyQt5.QtGui import QColor, QPalette, QPainter
    from PyQt5.QtWidgets import QApplication, QLabel, QFrame, QToolTip, QWidget
except ImportError:
    from PyQt6.QtCore import QObject, QEvent, Qt, QTimer, QPoint, QRectF
    from PyQt6.QtGui import QColor, QPalette, QPainter
    from PyQt6.QtWidgets import QApplication, QLabel, QFrame, QToolTip, QWidget
from .corners import rounded_path
from .material import paint_material


class TooltipLabel(QLabel):
    def __init__(self):
        super().__init__(None, Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setProperty("translucentui_hover_tip", True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAutoFillBackground(False)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setForegroundRole(QPalette.ColorRole.ToolTipText)
        self.setMargin(5)
        self.setWordWrap(True)
        self._background = QColor()
        self._border = QColor()
        self._radius = 8.0

    def configure(self, palette, border, radius=8.0):
        self._radius = radius
        self._background = QColor(palette.color(QPalette.ColorGroup.Inactive, QPalette.ColorRole.ToolTipBase))
        self._border = QColor(border)
        local = QPalette(palette)
        foreground = QColor(local.color(QPalette.ColorGroup.Inactive, QPalette.ColorRole.ToolTipText))
        foreground.setAlpha(255)
        for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive, QPalette.ColorGroup.Disabled):
            local.setColor(group, QPalette.ColorRole.ToolTipText, foreground)
            local.setColor(group, QPalette.ColorRole.WindowText, foreground)
        self.setPalette(local)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setClipRegion(event.region())
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 0))
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillPath(rounded_path(self, self._radius), self._background)
        paint_material(painter, self, self._radius)
        painter.setPen(self._border)
        radius = min(self._radius, self.width() / 2, self.height() / 2)
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
        painter.end()
        super().paintEvent(event)


class HoverTips(QObject):
    def __init__(self, parent):
        super().__init__(parent)
        self._label = None
        self._owner = None
        self._palette = None
        self._border = None
        self._radius = 8.0
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def configure(self, palette, border, radius=8.0):
        self._palette = QPalette(palette)
        self._border = QColor(border)
        self._radius = radius
        if self._label is not None:
            self._label.configure(self._palette, self._border, self._radius)

    def hide(self):
        self._timer.stop()
        self._owner = None
        if self._label is not None:
            self._label.hide()

    def close(self):
        self.hide()
        if self._label is not None:
            self._label.deleteLater()
            self._label = None

    def handle(self, widget, event):
        kind = event.type()
        if kind == QEvent.Type.ApplicationStateChange:
            self.hide()
            return False
        if widget is self._owner and kind in (QEvent.Type.Leave, QEvent.Type.Hide,
                                               QEvent.Type.MouseButtonPress, QEvent.Type.Wheel):
            self.hide()
        if kind != QEvent.Type.ToolTip or not isinstance(widget, QWidget):
            return False
        # Item views/resource previews generate their own tips through helpEvent.
        # Intercept only the ordinary tooltip string supplied by a control.
        text = widget.toolTip()
        if not text or self._palette is None:
            return False
        if QApplication.applicationState() != Qt.ApplicationState.ApplicationActive:
            return False
        if self._label is None:
            self._label = TooltipLabel()
        self._label.configure(self._palette, self._border, self._radius)
        QToolTip.hideText()
        self._label.setFont(QToolTip.font())
        screen = QApplication.screenAt(event.globalPos()) or QApplication.primaryScreen()
        bounds = screen.availableGeometry()
        self._label.setMaximumWidth(min(560, bounds.width()))
        self._label.setText(text)
        self._label.adjustSize()
        position = event.globalPos() + QPoint(12, 20)
        x = min(max(position.x(), bounds.left()), max(bounds.left(), bounds.right() - self._label.width() + 1))
        y = position.y()
        if y + self._label.height() > bounds.bottom() + 1:
            y = event.globalPos().y() - self._label.height() - 4
        y = max(bounds.top(), y)
        self._label.move(x, y)
        self._owner = widget
        self._label.show()
        duration = widget.toolTipDuration()
        self._timer.start(duration if duration > 0 else 10000)
        event.accept()
        return True
