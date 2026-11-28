"""Override hidden-layer text without reimplementing Krita's layer layout."""
try:
    from PyQt5.QtCore import Qt, QPoint, QPointF, QRect
    from PyQt5.QtGui import QColor, QPaintDevice, QPaintEngine, QPainter, QPalette, QPen
    from PyQt5.QtWidgets import QAbstractItemDelegate, QStyle, QStyleOptionViewItem
except ImportError:
    from PyQt6.QtCore import Qt, QPoint, QPointF, QRect
    from PyQt6.QtGui import QColor, QPaintDevice, QPaintEngine, QPainter, QPalette, QPen
    from PyQt6.QtWidgets import QAbstractItemDelegate, QStyle, QStyleOptionViewItem

from .combo import isdeleted
from .material import paint_material

# KisNodeModel::ShouldGrayOutRole: includes layers hidden by their parent.
HIDDEN_ROLE = int(Qt.ItemDataRole.UserRole) + 6


class _TextEngine(QPaintEngine):
    """Forward native text glyphs only, replacing color and text opacity."""
    def __init__(self, target, color):
        super().__init__(QPaintEngine.PaintEngineFeature.AllFeatures)
        self.target = target
        self.color = QColor(color)

    def begin(self, device):
        return True

    def end(self):
        return True

    def type(self):
        return QPaintEngine.Type.User

    def updateState(self, state):
        pass

    def drawTextItem(self, position, text):
        source = self.painter()
        target = self.target
        target.save()
        target.setWorldTransform(source.worldTransform())
        if source.hasClipping():
            target.setClipPath(source.clipPath(), Qt.ClipOperation.IntersectClip)
        target.setFont(text.font())
        target.setPen(QPen(self.color))
        target.setOpacity(1.0)
        # QPainter::drawTextItem is not exposed by PyQt. QTextItem supplies
        # the already-elided run and its font; QPointF drawText uses the same
        # baseline position and is available in both PyQt5 and PyQt6.
        target.drawText(position, text.text())
        target.restore()

    # The ordinary pass already drew frames, thumbnails, icons and backgrounds.
    def drawPixmap(self, *args): pass
    def drawImage(self, *args): pass
    def drawTiledPixmap(self, *args): pass
    def drawPath(self, *args): pass
    def drawPolygon(self, *args): pass
    def drawRects(self, *args): pass
    def drawLines(self, *args): pass
    def drawPoints(self, *args): pass
    def drawEllipse(self, *args): pass


class _TextDevice(QPaintDevice):
    def __init__(self, target, color):
        super().__init__()
        self.source = target.device()
        self.engine = _TextEngine(target, color)

    def paintEngine(self):
        return self.engine

    def metric(self, metric):
        # Match the real device's DPI/scale so native text elision and glyph
        # placement remain unchanged, including high-DPI displays.
        value = metric.value if hasattr(metric, 'value') else int(metric)
        source = self.source
        methods = {1: 'width', 2: 'height', 3: 'widthMM', 4: 'heightMM',
                   5: 'colorCount', 6: 'depth', 7: 'logicalDpiX', 8: 'logicalDpiY',
                   9: 'physicalDpiX', 10: 'physicalDpiY'}
        if value in methods:
            return int(getattr(source, methods[value])())
        if value == 11:
            return int(source.devicePixelRatioF())
        if value == 12:
            return int(source.devicePixelRatioF() * 65536)
        # Qt 6.8+ encoded fractional device ratio metrics.
        if value in (13, 14):
            import struct
            halves = struct.unpack('=ii', struct.pack('=d', source.devicePixelRatioF()))
            return halves[value - 13]
        return 0


class HiddenLayerTextDelegate(QAbstractItemDelegate):
    def __init__(self, view, original, color):
        super().__init__(view)
        self.original = original
        self.color = QColor(color)
        self.background_color = QColor(0, 0, 0, 0)
        self.guide_color = QColor(color)
        self.guide_color.setAlphaF(0.65)
        # Preserve native rename-editor commits and geometry notifications.
        original.commitData.connect(self.commitData.emit)
        original.closeEditor.connect(self.closeEditor.emit)
        original.sizeHintChanged.connect(self.sizeHintChanged.emit)

    def sizeHint(self, option, index):
        return self.original.sizeHint(option, index)

    def paint_gutters(self, viewport, event):
        # QTreeView paints its indentation BEFORE calling itemDelegate.paint.
        # Fill hidden-row gutters here, before native branch/guide rendering,
        # rather than painting over those lines after they have been drawn.
        view = self.parent()
        tree_column = view.treePosition()
        header = view.header()
        if tree_column < 0:
            tree_column = header.logicalIndex(0)
        if view.isColumnHidden(tree_column):
            return
        left = header.sectionViewportPosition(tree_column)
        right = left + header.sectionSize(tree_column) - 1
        x = max(0, min(viewport.width() - 1, (left + right) // 2))
        index = view.indexAt(QPoint(x, event.rect().top()))
        if not index.isValid():
            return
        painter = QPainter(viewport)
        painter.setClipRegion(event.region())
        try:
            while index.isValid():
                item = index.sibling(index.row(), tree_column)
                rect = view.visualRect(item)
                if rect.top() > event.rect().bottom():
                    break
                selection = view.selectionModel()
                selected = selection is not None and selection.isSelected(item)
                if item.data(HIDDEN_ROLE) and not selected and not rect.isEmpty():
                    if view.layoutDirection() == Qt.LayoutDirection.RightToLeft:
                        gutter = QRect(rect.right() + 1, rect.top(), right - rect.right(), rect.height())
                    else:
                        gutter = QRect(left, rect.top(), rect.left() - left, rect.height())
                    if not gutter.isEmpty() and gutter.intersects(event.rect()):
                        option = QStyleOptionViewItem()
                        option.rect = gutter
                        self._paint_background(painter, option)
                index = view.indexBelow(index)
        finally:
            painter.end()

    def _paint_background(self, painter, option):
        # Retain the full native selection color, even for an invisible layer.
        if option.state & QStyle.StateFlag.State_Selected:
            return False
        view = self.parent()
        root = view.window()
        # This is an independent RGBA background, not an opacity multiplier
        # or an additional overlay on top of the normal row's background.
        background = QColor(self.background_color)
        painter.save()
        painter.setClipRect(option.rect, Qt.ClipOperation.IntersectClip)
        # Replace the existing row pixels. A translucent SourceOver fill would
        # only add another layer and cannot make the existing background clearer.
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.fillRect(option.rect, background)
        paint_material(painter, view.viewport(), root.property('translucentui_popup_radius') or 0,
                       reference=root)
        painter.restore()
        return True

    def _paint_group_guides(self, painter, option, index):
        view = self.parent()
        tree_column = view.treePosition()
        header = view.header()
        if tree_column < 0:
            tree_column = header.logicalIndex(0)
        parent = index.parent()
        if index.column() != tree_column or not parent.isValid() or view.indentation() <= 0:
            return
        # Match NodeDelegate::drawBranches geometry. KisNodeViewColorScheme
        # uses a 16 logical-pixel icon; keep all existing indentation positions.
        indent = view.indentation()
        left = header.sectionViewportPosition(tree_column)
        right = left + header.sectionSize(tree_column) - 1
        rtl = option.direction == Qt.LayoutDirection.RightToLeft
        if rtl:
            gutter = QRect(option.rect.right() + 1, option.rect.top(),
                           right - option.rect.right(), option.rect.height())
            corner_x = gutter.left()
            spacing = indent
        else:
            gutter = QRect(left, option.rect.top(), option.rect.left() - left, option.rect.height())
            corner_x = gutter.right()
            spacing = -indent
        if gutter.isEmpty():
            return
        base = QPointF(corner_x + spacing / 2, gutter.top() + gutter.height() / 2 + 4)
        end = QPointF(base.x() + (-1 if rtl else 1) * min(indent, 16) / 2, base.y())
        top = QPointF(base.x(), base.y() - 8)
        painter.save()
        painter.setClipRect(gutter, Qt.ClipOperation.IntersectClip)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        painter.setOpacity(1.0)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(self.guide_color)
        pen.setWidthF(1.25)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.drawLine(base, end)
        painter.drawLine(base, top)
        # Continue the ancestor guides only where native hierarchy rules do.
        level_row = parent.row()
        parent = parent.parent()
        base += QPointF(spacing, 0)
        top += QPointF(spacing, 0)
        while parent.isValid():
            if index.model().rowCount(parent) > level_row + 1:
                painter.drawLine(base, top)
            base += QPointF(spacing, 0)
            top += QPointF(spacing, 0)
            level_row = parent.row()
            parent = parent.parent()
        painter.restore()

    def paint(self, painter, option, index):
        if isdeleted(self.original):
            return
        self._paint_group_guides(painter, option, index)
        if not index.data(HIDDEN_ROLE):
            self.original.paint(painter, option, index)
            return
        # Native NodeDelegate::drawText applies setOpacity(0.55). Hide that
        # text, but retain the native hidden appearance of thumbnails/icons.
        silent = QStyleOptionViewItem(option)
        custom_background = self._paint_background(painter, option)
        for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive,
                      QPalette.ColorGroup.Disabled):
            silent.palette.setColor(group, QPalette.ColorRole.Text, QColor(0, 0, 0, 0))
            if custom_background:
                for role in (QPalette.ColorRole.Window, QPalette.ColorRole.Base,
                             QPalette.ColorRole.AlternateBase):
                    silent.palette.setColor(group, role, QColor(0, 0, 0, 0))
        self.original.paint(painter, silent, index)
        # Ask Krita for its exact glyph positions, fonts, elision and optional
        # inline/two-line layer information. Only text reaches the real painter.
        device = _TextDevice(painter, self.color)
        text_painter = QPainter(device)
        try:
            text_painter.setFont(painter.font())
            text_painter.setWindow(painter.window())
            text_painter.setViewport(painter.viewport())
            text_painter.setWorldTransform(painter.worldTransform())
            text_painter.setRenderHints(painter.renderHints())
            self.original.paint(text_painter, option, index)
        finally:
            text_painter.end()

    def helpEvent(self, event, view, option, index):
        return self.original.helpEvent(event, view, option, index)

    def editorEvent(self, event, model, option, index):
        return self.original.editorEvent(event, model, option, index)

    def createEditor(self, parent, option, index):
        return self.original.createEditor(parent, option, index)

    def setEditorData(self, editor, index):
        self.original.setEditorData(editor, index)

    def setModelData(self, editor, model, index):
        self.original.setModelData(editor, model, index)

    def updateEditorGeometry(self, editor, option, index):
        self.original.updateEditorGeometry(editor, option, index)

    def destroyEditor(self, editor, index):
        self.original.destroyEditor(editor, index)
