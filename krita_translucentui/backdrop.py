"""Paint only the main-window background; leave all content to Krita."""
try:
    from PyQt5.QtCore import QObject, QEvent
    from PyQt5.QtGui import QColor, QPainter
except ImportError:
    from PyQt6.QtCore import QObject, QEvent
    from PyQt6.QtGui import QColor, QPainter
from .corners import rounded_path
from .material import paint_material


class WindowBackdrop(QObject):
    def eventFilter(self, widget, event):
        if event.type() == QEvent.Type.Paint:
            painter = QPainter(widget)
            # Replace the background instead of accumulating alpha on repaint.
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
            background = widget.property("translucentui_backdrop_color")
            if background is None:
                background = widget.palette().window()
            radius = widget.property('translucentui_popup_radius') or 0
            if radius > 0:
                painter.setClipRegion(event.region())
                painter.fillRect(event.rect(), QColor(0, 0, 0, 0))
                painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                painter.fillPath(rounded_path(widget, radius), background)
            else:
                painter.fillRect(event.rect(), background)
            if widget.property('translucentui_backdrop_color') is not None:
                paint_material(painter, widget, radius)
            painter.end()
        return False
