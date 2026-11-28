"""Theme hover feedback for native combo popup item delegates."""
try:
    from PyQt5.sip import isdeleted
    from PyQt5.QtCore import Qt, QPointF
    from PyQt5.QtGui import QBrush, QPalette, QPolygonF, QTransform
    from PyQt5.QtWidgets import QStyledItemDelegate, QStyle, QStyleOptionViewItem
except ImportError:
    from PyQt6.sip import isdeleted
    from PyQt6.QtCore import Qt, QPointF
    from PyQt6.QtGui import QBrush, QPalette, QPolygonF, QTransform
    from PyQt6.QtWidgets import QStyledItemDelegate, QStyle, QStyleOptionViewItem


class ComboHoverDelegate(QStyledItemDelegate):
    def __init__(self, view, original, color, foreground):
        super().__init__(view)
        self.original = original
        self.color = color
        self.foreground = foreground

    def sizeHint(self, option, index):
        if isdeleted(self.original):
            return super().sizeHint(option, index)
        return self.original.sizeHint(option, index)

    def paint(self, painter, option, index):
        state = QStyle.StateFlag
        active = option.state & (state.State_Selected | state.State_MouseOver)
        separator = index.data(Qt.ItemDataRole.AccessibleDescriptionRole) == "separator"
        if not active or not option.state & state.State_Enabled or separator:
            if isdeleted(self.original):
                super().paint(painter, option, index)
            else:
                self.original.paint(painter, option, index)
            return
        # KisCategorizedItemDelegate has no Q_OBJECT, so QObject.inherits()
        # cannot identify it. The view has a metaobject and its model exposes
        # IsHeaderRole (UserRole + 1), including through its sorting proxy.
        if (self.parent().inherits('KisCategorizedListView')
                and index.data(int(Qt.ItemDataRole.UserRole) + 1)):
            # Krita category headers use centered text and a disclosure triangle,
            # not the normal left-aligned item layout. Preserve that geometry
            # while replacing only the hover background.
            painter.save()
            painter.fillRect(option.rect, self.color)
            foreground = option.palette.color(QPalette.ColorRole.ButtonText)
            painter.setPen(foreground)
            painter.setBrush(foreground)
            painter.drawText(option.rect, Qt.AlignmentFlag.AlignCenter,
                             str(index.data(Qt.ItemDataRole.DisplayRole) or ''))
            size = option.rect.height()
            transform = QTransform()
            transform.translate(option.rect.x() + size / 2,
                                option.rect.y() + size / 2)
            transform.scale(size, size)
            if not index.data(int(Qt.ItemDataRole.UserRole) + 2):
                transform.rotate(-90)
            triangle = QPolygonF([QPointF(-0.2, -0.2), QPointF(0.2, -0.2),
                                  QPointF(0.0, 0.2)])
            painter.drawPolygon(transform.map(triangle))
            painter.restore()
            return
        # Qt's private combo menu delegate asks the native menu style to paint
        # selection, bypassing item QSS. Paint the tint once, then draw a normal
        # item so the style cannot replace it with its own dark selection panel.
        item = QStyleOptionViewItem(option)
        self.initStyleOption(item, index)
        item.state &= ~(state.State_Selected | state.State_MouseOver | state.State_HasFocus)
        item.features &= ~QStyleOptionViewItem.ViewItemFeature.Alternate
        item.backgroundBrush = QBrush(Qt.BrushStyle.NoBrush)
        for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive):
            item.palette.setColor(group, QPalette.ColorRole.Text, self.foreground)
        painter.save()
        painter.fillRect(item.rect, self.color)
        style = item.widget.style() if item.widget is not None else self.parent().style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, item, painter, item.widget)
        painter.restore()
