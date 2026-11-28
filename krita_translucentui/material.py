"""Portable acrylic-like surface decoration; no desktop capture or blur."""
import random

try:
    from PyQt5.QtCore import QPoint, QRectF, Qt
    from PyQt5.QtGui import QBrush, QColor, QImage, QLinearGradient, QPainter, QPen, QPixmap
    from PyQt5.QtWidgets import QApplication, QWidget
except ImportError:
    from PyQt6.QtCore import QPoint, QRectF, Qt
    from PyQt6.QtGui import QBrush, QColor, QImage, QLinearGradient, QPainter, QPen, QPixmap
    from PyQt6.QtWidgets import QApplication, QWidget

from .corners import rounded_path

_noise_brush = None


def set_material_enabled(enabled):
    app = QApplication.instance()
    enabled = bool(enabled)
    if bool(app.property('translucentui_acrylic_active')) == enabled:
        return
    app.setProperty('translucentui_acrylic_active', enabled)
    for window in app.topLevelWidgets():
        window.update()
        for child in window.findChildren(QWidget):
            child.update()


def _noise():
    global _noise_brush
    if _noise_brush is None:
        # Build once, using a private seed. Repaints reuse exactly the same
        # texture: no animation, flicker, disk access or global RNG changes.
        generator = random.Random(2077)
        image = QImage(96, 96, QImage.Format.Format_ARGB32_Premultiplied)
        for y in range(96):
            for x in range(96):
                value = 255 if generator.getrandbits(1) else 0
                image.setPixelColor(x, y, QColor(value, value, value, generator.randrange(3, 14)))
        _noise_brush = QBrush(QPixmap.fromImage(image))
    return _noise_brush


def paint_material(painter, widget, radius=0.0, reference=None):
    app = QApplication.instance()
    if not app.property('translucentui_acrylic_active'):
        return
    painter.save()
    # SourceAtop changes the tint but leaves the destination alpha intact.
    # Fully clear regions stay clear; repeated paints start from a fresh base.
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceAtop)
    root = reference or widget
    if reference is not None and root is not widget:
        offset = widget.mapTo(root, QPoint(0, 0))
        painter.translate(-offset.x(), -offset.y())
    if radius > 0:
        painter.setClipPath(rounded_path(root, radius), Qt.ClipOperation.IntersectClip)
    rect = QRectF(root.rect())
    gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
    gradient.setColorAt(0.0, QColor(255, 255, 255, 24))
    gradient.setColorAt(0.45, QColor(255, 255, 255, 3))
    gradient.setColorAt(1.0, QColor(0, 0, 0, 18))
    painter.fillRect(rect, QBrush(gradient))
    painter.fillRect(rect, _noise())
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setBrush(QBrush())
    edge = rect.adjusted(0.5, 0.5, -0.5, -0.5)
    painter.setPen(QPen(QColor(255, 255, 255, 42), 1.0))
    painter.drawRoundedRect(edge, radius, radius)
    painter.setPen(QPen(QColor(0, 0, 0, 20), 1.0))
    painter.drawRoundedRect(edge.adjusted(1, 1, -1, -1), max(0, radius - 1), max(0, radius - 1))
    painter.restore()
