"""Rounded popup geometry shared by backdrop painting and content clipping."""
try:
    from PyQt5.QtCore import QRectF
    from PyQt5.QtGui import QPainterPath, QRegion
except ImportError:
    from PyQt6.QtCore import QRectF
    from PyQt6.QtGui import QPainterPath, QRegion


def rounded_path(widget, radius):
    radius = min(radius, widget.width() / 2, widget.height() / 2)
    path = QPainterPath()
    path.addRoundedRect(QRectF(widget.rect()), radius, radius)
    return path


def update_popup_mask(widget, state, radius):
    original = state['popup_mask']
    if radius > 0 and not widget.size().isEmpty():
        mask = QRegion(rounded_path(widget, radius).toFillPolygon().toPolygon())
        if not original.isEmpty():
            mask = mask.intersected(original)
        if widget.mask() != mask:
            widget.setMask(mask)
    elif original.isEmpty():
        widget.clearMask()
    else:
        widget.setMask(original)
