"""Avoid a second Window fill underneath Krita's advanced color selector."""
from krita import Krita

try:
    from PyQt5.QtGui import QColor, QPainter
except ImportError:
    from PyQt6.QtGui import QColor, QPainter


def flatten_selector_background(widget, event):
    # KisColorSelector paints qApp->palette().window(), ignoring the local
    # transparent Window role. Remove the inherited backdrop in its dirty region
    # first; the native paintEvent then puts back exactly one theme background
    # and paints the color ring/components normally. Do not consume the event.
    if not widget.inherits("KisColorSelector") or widget.isWindow():
        return
    window = widget.window()
    if not window.property("translucentui_flattened"):
        return
    if window.property("translucentui_backdrop_color") is None:
        return
    # An explicitly chosen selector background is a user override, not another
    # theme layer. Read it at paint time so Krita's settings apply immediately.
    custom = Krita.instance().readSetting(
        "advancedColorSelector", "useCustomColorForBackground", "false")
    if custom.strip().lower() in ("true", "1", "yes", "on"):
        return
    painter = QPainter(widget)
    painter.setClipRegion(event.region())
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
    painter.fillRect(event.rect(), QColor(0, 0, 0, 0))
    painter.end()
