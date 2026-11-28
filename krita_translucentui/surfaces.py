"""One translucent popup backdrop and translucent ordinary button fills."""
try:
    from PyQt5.QtCore import QObject, QEvent, Qt, QTimer
    from PyQt5.QtGui import QColor, QPalette, QPainter
    from PyQt5.QtWidgets import QApplication, QWidget, QMenu, QDialog, QPushButton, QToolButton, QMenuBar, QComboBox, QAbstractItemView, QScrollBar, QStyle, QStyleOptionSlider, QTabBar, QToolTip
except ImportError:
    from PyQt6.QtCore import QObject, QEvent, Qt, QTimer
    from PyQt6.QtGui import QColor, QPalette, QPainter
    from PyQt6.QtWidgets import QApplication, QWidget, QMenu, QDialog, QPushButton, QToolButton, QMenuBar, QComboBox, QAbstractItemView, QScrollBar, QStyle, QStyleOptionSlider, QTabBar, QToolTip
from .palette import ROLE, GROUP
from .backdrop import WindowBackdrop
from .scrollbars import scrollbar_css
from .tooltips import HoverTips
from .selector import flatten_selector_background
from .combo import ComboHoverDelegate, isdeleted
from .corners import update_popup_mask
from .material import paint_material
from .layertext import HiddenLayerTextDelegate


def rgba(color, alpha=None):
    values = color.getRgb()[:3] + (color.alpha() if alpha is None else alpha,)
    return "rgba(%d,%d,%d,%d)" % values


class ElevatedSurfaces(QObject):
    def __init__(self, parent, initial_enabled=False):
        super().__init__(parent)
        self._enabled = initial_enabled
        self._states = {}
        self._applying = set()
        self._palette = QPalette(QApplication.palette())
        self._hidden_layer_text = self._palette.color(ROLE.PlaceholderText)
        self._hidden_layer_background = QColor(self._palette.color(ROLE.Base))
        self._hidden_layer_background.setAlphaF(0.25)
        self._color = self._palette.color(ROLE.Window)
        self._popup_opacity = self._color.alphaF()
        self._dialog_opacity = self._color.alphaF()
        self._combo_opacity = self._palette.color(ROLE.Button).alphaF()
        self._hover_color = self._default_hover(self._palette)
        self._surface_colors = {}
        self._scrollbar_colors_enabled = False
        self._flatten_toolbox = False
        self._popup_corner_radius = 8.0
        self._hover_tips = HoverTips(self)
        QApplication.instance().installEventFilter(self)

    @staticmethod
    def _default_hover(palette):
        return QColor(palette.color(ROLE.Highlight))

    def _surface_color(self, key, role):
        return self._surface_colors.get(key, self._palette.color(role))

    @staticmethod
    def _kind(widget):
        if not isinstance(widget, QWidget) or widget.property("translucentui_hover_tip"):
            return None
        # Native previews/floating messages own their frames, cached painting
        # and fade animation. Never treat them as flattened dialog containers
        # or generic popup backdrops, even when parented to a settings dialog.
        if (widget.inherits("KoItemToolTip") or widget.inherits("KisFloatingMessage")
                or (widget.isWindow() and widget.windowType() == Qt.WindowType.ToolTip)):
            return "tooltip"
        if widget.inherits("KisSliderSpinBox") or widget.inherits("KisDoubleSliderSpinBox"):
            return "slider_spinbox"
        if isinstance(widget, QTabBar) and isinstance(widget.window(), QDialog):
            return "dialog_tabs"
        if ElevatedSurfaces._is_dialog_panel(widget):
            return "dialog_panel"
        if widget.inherits("KoToolBox"):
            return "toolbox"
        if widget.property("translucentui_toolbox_clear"):
            return "toolbox_container"
        # Scrollbar transparency also marks the item-view shell as a host.
        # Keep its item-view behavior on later configure/Show passes instead
        # of letting that marker hide combo delegate/hover handling.
        if isinstance(widget, QAbstractItemView):
            return "itemview"
        if widget.property("translucentui_scrollbar_host"):
            return "scrollbar_host"
        if isinstance(widget, QScrollBar):
            return 'scrollbar'
        if isinstance(widget, QComboBox):
            return "combobox"
        if isinstance(widget, QMenuBar):
            return "menubar"
        if widget.isWindow():
            if isinstance(widget, QDialog):
                return "dialog"
            if isinstance(widget, QMenu) or widget.windowType() == Qt.WindowType.Popup:
                return "menu"
        if isinstance(widget, (QPushButton, QToolButton)):
            # Color swatches represent actual painting colors and must stay opaque.
            name = widget.metaObject().className().lower()
            if not any(word in name for word in ("color", "swatch", "palette")):
                return "button"
        return None

    @staticmethod
    def _is_dialog_panel(widget):
        if widget.isWindow() or not isinstance(widget.window(), QDialog):
            return False
        # Only structural containers/pages. Leave edits, lists, color previews
        # and other custom-painted controls to their own configured roles.
        if isinstance(widget, (QAbstractItemView, QScrollBar, QComboBox, QPushButton, QToolButton)):
            return False
        if any(widget.inherits(name) for name in ('QLineEdit', 'QAbstractSpinBox', 'QOpenGLWidget')):
            return False
        name = widget.metaObject().className()
        if name in ('QWidget', 'QFrame', 'QStackedWidget', 'QTabWidget', 'QGroupBox'):
            return True
        parent = widget.parentWidget()
        return parent is not None and parent.inherits('QStackedWidget')

    def configure(self, palette, color, popup_opacity, dialog_opacity, combo_opacity=None, hover_color=None, surface_colors=None, scrollbar_colors_enabled=False, flatten_toolbox=False, popup_corner_radius=8.0, hidden_layer_text=None, hidden_layer_background=None):
        self._palette = QPalette(palette)
        self._hidden_layer_text = QColor(hidden_layer_text if hidden_layer_text is not None
                                        else self._palette.color(ROLE.PlaceholderText))
        self._hidden_layer_background = QColor(hidden_layer_background if hidden_layer_background is not None
                                              else self._palette.color(ROLE.Base))
        self._color = QColor(color)
        self._popup_opacity = popup_opacity
        self._dialog_opacity = dialog_opacity
        self._combo_opacity = palette.color(ROLE.Button).alphaF() if combo_opacity is None else combo_opacity
        self._surface_colors = surface_colors or {}
        self._scrollbar_colors_enabled = scrollbar_colors_enabled
        self._flatten_toolbox = flatten_toolbox
        self._popup_corner_radius = popup_corner_radius
        self._hover_color = QColor(hover_color) if hover_color is not None else self._default_hover(palette)
        self._enabled = True
        # QToolTip has its own palette cache; QApplication.setPalette alone is insufficient.
        QToolTip.setPalette(self._palette)
        self._hover_tips.configure(self._palette, self._surface_color("PopupBorderColor", ROLE.WindowText), self._popup_corner_radius)
        if not self._scrollbar_colors_enabled:
            for state in list(self._states.values()):
                try:
                    self._restore_scrollbar_background(state['widget'], state)
                except RuntimeError:
                    pass
        for widget in QApplication.allWidgets():
            self._apply(widget)
            if widget.inherits("KisColorSelector"):
                widget.update()
        # Combo repolishing can delete/recreate its private delegate while
        # applying parent styles. Install ours after all stylesheet changes.
        for state in list(self._states.values()):
            widget = state['widget']
            if (not isdeleted(widget) and isinstance(widget, QAbstractItemView)
                    and widget.property('translucentui_combo_popup')):
                self._ensure_combo_delegate(widget, state)
            elif (not isdeleted(widget) and isinstance(widget, QAbstractItemView)
                    and widget.inherits('NodeView')):
                self._ensure_layer_text_delegate(widget, state)

    def eventFilter(self, widget, event):
        if (self._enabled and event.type() in (QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.Paint)
                and isinstance(widget, QWidget)
                and (widget.property('translucentui_elevated') or widget.property('translucentui_tooltip_round'))):
            state = self._states.get(id(widget))
            if state is not None and 'popup_mask' in state:
                update_popup_mask(widget, state, self._popup_corner_radius)
        if (self._enabled and event.type() == QEvent.Type.Paint
                and isinstance(widget, QWidget)):
            view = widget.parentWidget()
            if isinstance(view, QAbstractItemView) and widget is view.viewport():
                if view.inherits('QComboBoxListView') and not view.property('translucentui_combo_popup'):
                    # Tool-option combos may create their internal view only
                    # when opened, after the last complete theme application.
                    self._apply_itemview(view, self._remember(view, 'itemview'))
                if view.property('translucentui_combo_popup'):
                    self._ensure_combo_delegate(view, self._remember(view, 'itemview'))
                elif view.inherits('NodeView'):
                    state = self._remember(view, 'itemview')
                    self._ensure_layer_text_delegate(view, state)
                    delegate = state.get('layer_text_delegate')
                    if delegate is not None and not isdeleted(delegate):
                        delegate.paint_gutters(widget, event)
        if self._enabled and self._hover_tips.handle(widget, event):
            return True
        if (self._enabled and self._flatten_toolbox and event.type() == QEvent.Type.Paint
                and isinstance(widget, QWidget)):
            flatten_selector_background(widget, event)
        if (self._enabled and self._flatten_toolbox and event.type() == QEvent.Type.Paint
                and isinstance(widget, QWidget) and widget.property('translucentui_dialog_panel_clear')):
            self._paint_dialog_panel(widget, event)
        if (self._enabled and self._scrollbar_colors_enabled
                and event.type() == QEvent.Type.Paint and isinstance(widget, QScrollBar)):
            if self._paint_workspace_scrollbar(widget, event):
                return True
        if self._enabled and event.type() in (QEvent.Type.Polish, QEvent.Type.Show):
            self._apply(widget)
        return False

    def _remember(self, widget, kind):
        key = id(widget)
        if key not in self._states:
            self._states[key] = {"widget": widget, "kind": kind,
                                 "stylesheet": widget.styleSheet(),
                                 "autofill": widget.autoFillBackground()}
            widget.destroyed.connect(lambda _=None, key=key: self._states.pop(key, None))
        return self._states[key]

    def _apply(self, widget):
        kind = self._kind(widget)
        key = id(widget)
        if kind is None or key in self._applying:
            return
        self._applying.add(key)
        try:
            state = self._remember(widget, kind)
            if kind == "tooltip":
                self._apply_tooltip(widget, state)
            elif kind == "slider_spinbox":
                self._apply_slider_spinbox(widget, state)
            elif kind == "dialog_tabs":
                self._apply_dialog_tabs(widget, state)
            elif kind == "dialog_panel":
                self._apply_dialog_panel(widget, state)
            elif kind == "toolbox":
                self._apply_toolbox(widget)
            elif kind == "toolbox_container":
                self._apply_toolbox_container(widget, state)
            elif kind == "button":
                self._apply_button(widget, state)
            elif kind == "menubar":
                self._apply_menubar(widget, state)
            elif kind == "combobox":
                self._apply_combobox(widget, state)
            elif kind == "itemview":
                self._apply_itemview(widget, state)
            elif kind == 'scrollbar_host':
                self._clear_scrollbar_background(widget, state, host=True)
            elif kind == 'scrollbar':
                self._apply_scrollbar(widget, state)
            else:
                self._apply_window(widget, state, kind)
        finally:
            self._applying.discard(key)

    def _apply_slider_spinbox(self, widget, state):
        # Krita paints the progress fill from the spinbox's local Highlight,
        # including when the actual painting happens in its child line edit.
        # Explicit local roles can retain the startup theme after app.setPalette.
        if 'slider_palette' not in state:
            state['slider_palette'] = QPalette(widget.palette())
        palette = QPalette(widget.palette())
        for group in (GROUP.Active, GROUP.Inactive, GROUP.Disabled):
            for role in (ROLE.Highlight, ROLE.HighlightedText):
                palette.setBrush(group, role, self._palette.brush(group, role))
        if widget.palette() != palette:
            widget.setPalette(palette)
        widget.update()
        # Update child painting surfaces without changing numeric values, edit
        # mode, range or the validation colors owned by Krita's line edit.
        for child in widget.findChildren(QWidget):
            child.update()

    def _apply_tooltip(self, widget, state):
        # Only clip the native tip's outline. Keep its own fill/paint/fade path,
        # which is required by resource previews and brush-size messages.
        if widget.isWindow():
            if 'popup_mask' not in state:
                state['popup_mask'] = widget.mask()
            widget.setProperty('translucentui_tooltip_round', True)
            update_popup_mask(widget, state, self._popup_corner_radius)
        # KoItemToolTip relies on native background filling; disabling autofill
        # removes its panel. Other tips paint Window instead of ToolTipBase and
        # can inherit the flattened main window's transparent Window role.
        # Supply an independent, unflattened palette without changing native
        # window attributes, autofill, stylesheets, geometry or fade animation.
        if 'tooltip_palette' not in state:
            state['tooltip_palette'] = QPalette(widget.palette())
        palette = QPalette(self._palette)
        for group in (GROUP.Active, GROUP.Inactive, GROUP.Disabled):
            background = palette.color(group, ROLE.ToolTipBase)
            foreground = palette.color(group, ROLE.ToolTipText)
            for role in (ROLE.Window, ROLE.Base):
                palette.setColor(group, role, background)
            for role in (ROLE.WindowText, ROLE.Text):
                palette.setColor(group, role, foreground)
        if widget.palette() != palette:
            widget.setPalette(palette)
        widget.update()

    def _apply_dialog_tabs(self, widget, state):
        widget.setProperty('translucentui_dialog_tabs', True)
        selector = 'QTabBar[translucentui_dialog_tabs="true"]'
        background = rgba(self._surface_color('TabBackgroundColor', ROLE.Window))
        selected = rgba(self._surface_color('TabSelectedBackgroundColor', ROLE.Highlight))
        text = rgba(self._surface_color('TabTextColor', ROLE.WindowText))
        css = ('\n' + selector + ' { background-color: transparent; border: none; }\n'
               + selector + '::tab { background: ' + background
               + '; color: ' + text + '; border: 1px solid transparent; }\n'
               # Apply selection only to the tab title, never the pane/container.
               + selector + '::tab:selected { background: ' + selected + '; }')
        stylesheet = state['stylesheet'] + css
        if widget.styleSheet() != stylesheet:
            widget.setStyleSheet(stylesheet)
        widget.update()

    def _apply_dialog_panel(self, widget, state):
        if self._flatten_toolbox:
            if 'panel_opaque' not in state:
                state['panel_opaque'] = widget.testAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
            widget.setProperty('translucentui_dialog_panel_clear', True)
            # Keep palette roles intact for custom-painted descendants.
            # The paint filter replaces this panel's pixels with the same single
            # translucent backdrop as the dialog instead of stacking another fill.
            widget.setAutoFillBackground(False)
            widget.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, False)
            # No descendant selector: input/list Base and button fills survive.
            css = ('\nQWidget[translucentui_dialog_panel_clear="true"] '
                   '{ background-color: transparent; }\n'
                   'QTabWidget[translucentui_dialog_panel_clear="true"]::pane '
                   '{ background-color: transparent; }\n'
                   'QGroupBox[translucentui_dialog_panel_clear="true"]::title '
                   '{ background-color: transparent; }')
            stylesheet = state['stylesheet'] + css
        else:
            self._restore_dialog_panel(widget, state)
            stylesheet = state['stylesheet']
        if widget.styleSheet() != stylesheet:
            widget.setStyleSheet(stylesheet)
        widget.update()

    def _paint_dialog_panel(self, widget, event):
        background = widget.window().property('translucentui_backdrop_color')
        if background is None:
            return
        painter = QPainter(widget)
        painter.setClipRegion(event.region())
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.fillRect(event.rect(), background)
        # Match the root material's coordinates so flattened pages do not
        # acquire separate gradients or repeatedly stacked noise layers.
        window = widget.window()
        paint_material(painter, widget, window.property('translucentui_popup_radius') or 0,
                       reference=window)
        painter.end()

    def _restore_dialog_panel(self, widget, state):
        widget.setProperty('translucentui_dialog_panel_clear', None)
        widget.setPalette(QPalette())
        widget.setAutoFillBackground(state['autofill'])
        if 'panel_opaque' in state:
            widget.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, state.pop('panel_opaque'))

    def _apply_toolbox(self, widget):
        # The toolbox lives inside a scroll viewport and a docker. Clear these
        # containers only; never apply a descendant-wide rule to drawing controls.
        current = widget
        while current is not None and not current.isWindow():
            if current.inherits("QMainWindow"):
                break
            if isinstance(current, QWidget):
                state = self._remember(current, "toolbox_container")
                self._apply_toolbox_container(current, state)
            if current.inherits("QDockWidget"):
                break
            current = current.parentWidget()

    def _apply_toolbox_container(self, widget, state):
        if self._flatten_toolbox:
            widget.setProperty("translucentui_toolbox_clear", True)
            palette = QPalette(self._palette)
            for group in (GROUP.Active, GROUP.Inactive, GROUP.Disabled):
                for role in (ROLE.Window, ROLE.Base, ROLE.AlternateBase):
                    color = palette.color(group, role)
                    color.setAlpha(0)
                    palette.setColor(group, role, color)
            widget.setAutoFillBackground(False)
            if widget.palette() != palette:
                widget.setPalette(palette)
            stylesheet = state["stylesheet"] + ('\nQWidget[translucentui_toolbox_clear="true"] '
                                               '{ background-color: transparent; }')
        else:
            widget.setProperty("translucentui_toolbox_clear", None)
            widget.setPalette(QPalette())
            widget.setAutoFillBackground(state["autofill"])
            stylesheet = state["stylesheet"]
        if widget.styleSheet() != stylesheet:
            widget.setStyleSheet(stylesheet)
        widget.update()

    def _apply_window(self, widget, state, kind):
        if 'popup_mask' not in state:
            state['popup_mask'] = widget.mask()
        widget.setProperty('translucentui_popup_radius', self._popup_corner_radius)
        update_popup_mask(widget, state, self._popup_corner_radius)
        if "backdrop" not in state:
            # Prepare the ARGB window at Polish / before its first Show.
            # Do not recreate, hide or resize an already-visible window.
            if not widget.isVisible():
                widget.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            backdrop = WindowBackdrop(widget)
            widget.installEventFilter(backdrop)
            state["backdrop"] = backdrop
        background = QColor(self._color)
        background.setAlphaF(self._dialog_opacity if kind == "dialog" else self._popup_opacity)
        palette = QPalette(self._palette)
        for group in (GROUP.Active, GROUP.Inactive, GROUP.Disabled):
            clear = QColor(background)
            clear.setAlpha(0)
            palette.setColor(group, ROLE.Window, clear)
            # Keep Base, AlternateBase and Button alpha; do not force opaque fills.
            for name in ("WindowText", "Text", "ButtonText", "HighlightedText", "ToolTipText"):
                color = palette.color(group, getattr(ROLE, name))
                color.setAlpha(255)
                palette.setColor(group, getattr(ROLE, name), color)
        widget.setProperty("translucentui_elevated", kind)
        widget.setProperty("translucentui_backdrop_color", background)
        widget.setAutoFillBackground(False)
        if widget.palette() != palette:
            widget.setPalette(palette)
        # The custom backdrop paints exactly once. Suppress the native menu panel
        # fill, which can otherwise turn the surface opaque or layer alpha twice.
        rules = ('\nQWidget[translucentui_elevated="menu"], QWidget[translucentui_elevated="dialog"] '
                 '{ background-color: transparent; }\n'
                 'QMenu[translucentui_elevated="menu"] { border: 1px solid '
                 + rgba(self._surface_color("PopupBorderColor", ROLE.WindowText))
                 + '; border-radius: ' + str(self._popup_corner_radius) + 'px; }\n'
                 'QMenu[translucentui_elevated="menu"]::item:selected { background-color: '
                 + rgba(self._hover_color) + '; }')
        stylesheet = state["stylesheet"] + rules
        if widget.styleSheet() != stylesheet:
            widget.setStyleSheet(stylesheet)
        widget.update()

    def _apply_menubar(self, widget, state):
        # Menu-bar chrome reveals the same main-window backdrop as its neighbors.
        palette = QPalette(self._palette)
        for group in (GROUP.Active, GROUP.Inactive, GROUP.Disabled):
            for role in (ROLE.Window, ROLE.Base, ROLE.Button):
                color = palette.color(group, role)
                color.setAlpha(0)
                palette.setColor(group, role, color)
            for role in (ROLE.WindowText, ROLE.Text, ROLE.ButtonText):
                color = palette.color(group, role)
                color.setAlpha(255)
                palette.setColor(group, role, color)
        widget.setProperty("translucentui_menubar_clear", True)
        widget.setAutoFillBackground(False)
        if widget.palette() != palette:
            widget.setPalette(palette)
        selector = 'QMenuBar[translucentui_menubar_clear="true"]'
        # Krita's native menu style can ignore palette-only text changes.
        # Specify the same template-controlled foreground in the local stylesheet.
        foreground = rgba(self._palette.color(GROUP.Active, ROLE.WindowText))
        disabled_foreground = rgba(self._palette.color(GROUP.Disabled, ROLE.WindowText))
        css = ("\n" + selector + " { background-color: transparent; border: none; color: "
               + foreground + "; }\n"
               + selector + "::item { background-color: transparent; border: none; color: "
               + foreground + "; }\n"
               + selector + "::item:selected { background-color: "
               + rgba(self._hover_color) + "; color: " + foreground + "; }\n"
               + selector + "::item:pressed { background-color: "
               + rgba(self._surface_color("MenuBarPressedBackgroundColor", ROLE.Button))
               + "; color: " + foreground + "; }\n"
               + selector + "::item:disabled { background-color: transparent; color: "
               + disabled_foreground + "; }")
        stylesheet = state["stylesheet"] + css
        if widget.styleSheet() != stylesheet:
            widget.setStyleSheet(stylesheet)
        widget.update()

    def _ensure_combo_delegate(self, widget, state):
        delegate = state.get('combo_delegate')
        if delegate is None or isdeleted(delegate) or widget.itemDelegate() is not delegate:
            original = widget.itemDelegate()
            previous = delegate
            delegate = ComboHoverDelegate(widget, original, self._hover_color,
                                          self._palette.color(ROLE.HighlightedText))
            state['combo_delegate'] = delegate
            widget.setItemDelegate(delegate)
            if previous is not None and not isdeleted(previous):
                previous.deleteLater()
        delegate.color = self._hover_color
        delegate.foreground = self._palette.color(ROLE.HighlightedText)

    def _apply_itemview(self, widget, state):
        state['kind'] = 'itemview'
        widget.setProperty("translucentui_view_hover", True)
        ancestor = widget.parentWidget()
        while ancestor is not None and not isinstance(ancestor, QComboBox):
            ancestor = ancestor.parentWidget()
        if ancestor is not None or widget.inherits('QComboBoxListView'):
            # A combo popup moves its current selection with the mouse (and
            # keyboard), so :hover:!selected never styles the highlighted row.
            # Cover both item-view and menu-style combo delegates locally.
            widget.setProperty("translucentui_combo_popup", True)
            selector = 'QAbstractItemView[translucentui_combo_popup="true"]'
            hover = rgba(self._hover_color)
            text = rgba(self._palette.color(ROLE.HighlightedText))
            css = ('\n' + selector + ' { selection-background-color: ' + hover
                   + '; selection-color: ' + text + '; }\n'
                   + selector + '::item:selected:enabled, '
                   + selector + '::item:hover:enabled { background-color: '
                   + hover + '; color: ' + text + '; }')
        else:
            widget.setProperty("translucentui_combo_popup", None)
            # Ordinary lists retain their separate persistent selection color.
            css = ('\nQAbstractItemView[translucentui_view_hover="true"]::item:hover:!selected '
                   '{ background-color: ' + rgba(self._hover_color) + '; }')
            ancestor = widget.parentWidget()
            while ancestor is not None and not ancestor.inherits('KisWelcomePageWidget'):
                ancestor = ancestor.parentWidget()
            if ancestor is not None:
                if 'welcome_palette' not in state:
                    state['welcome_palette'] = QPalette(widget.palette())
                widget.setProperty('translucentui_welcome_view', True)
                palette = QPalette(widget.palette())
                for group in (GROUP.Active, GROUP.Inactive, GROUP.Disabled):
                    palette.setColor(group, ROLE.Highlight, self._hover_color)
                widget.setPalette(palette)
        if widget.inherits('NodeView'):
            widget.setProperty('translucentui_layer_view', True)
            # Native tree branch rendering should extend a selected row's
            # background into its indentation, rather than exposing View Base.
            css += ('\nQTreeView[translucentui_layer_view="true"] '
                    '{ show-decoration-selected: 1; }')
        stylesheet = state["stylesheet"] + css
        if widget.styleSheet() != stylesheet:
            widget.setStyleSheet(stylesheet)
        if widget.property('translucentui_combo_popup'):
            self._ensure_combo_delegate(widget, state)
        elif widget.inherits('NodeView'):
            self._ensure_layer_text_delegate(widget, state)
        widget.update()
        widget.viewport().update()

    def _ensure_layer_text_delegate(self, widget, state):
        # Preserve the template's secondary-text alpha; do not add Krita's
        # native hidden-layer 0.55 opacity or normalize this to opaque text.
        color = QColor(self._hidden_layer_text)
        delegate = state.get('layer_text_delegate')
        if delegate is None or isdeleted(delegate) or widget.itemDelegate() is not delegate:
            previous = delegate
            original = widget.itemDelegate()
            if original is None or isdeleted(original):
                return
            delegate = HiddenLayerTextDelegate(widget, original, color)
            state['layer_text_delegate'] = delegate
            widget.setItemDelegate(delegate)
            if previous is not None and not isdeleted(previous):
                previous.deleteLater()
        delegate.color = QColor(color)
        delegate.background_color = QColor(self._hidden_layer_background)
        guide_color = self._surface_colors.get('LayerGroupGuideColor')
        if guide_color is None:
            guide_color = QColor(self._palette.color(ROLE.PlaceholderText))
            guide_color.setAlphaF(0.65)
        delegate.guide_color = QColor(guide_color)

    def _apply_scrollbar(self, widget, state):
        widget.setProperty('translucentui_scrollbar', True if self._scrollbar_colors_enabled else None)
        rules = ''
        if self._scrollbar_colors_enabled:
            self._clear_scrollbar_background(widget, state)
            host = widget.parentWidget()
            # Qt scrollbar containers and their scroll-area shell are separate
            # from the viewport. Do not touch the canvas/list viewport itself.
            if host is not None and host.objectName() in ('qt_scrollarea_hcontainer', 'qt_scrollarea_vcontainer'):
                self._clear_scrollbar_background(host, self._remember(host, 'scrollbar_host'), host=True)
                host = host.parentWidget()
            if host is not None and host.inherits('QAbstractScrollArea'):
                self._clear_scrollbar_background(host, self._remember(host, 'scrollbar_host'), host=True)
            if 'scrollbar_extent' not in state:
                state['scrollbar_extent'] = widget.style().pixelMetric(QStyle.PixelMetric.PM_ScrollBarExtent, None, widget)
            selector = 'QScrollBar[translucentui_scrollbar=' + chr(34) + 'true' + chr(34) + ']'
            if 'drag_slots' not in state:
                pressed = lambda w=widget: self._set_scrollbar_dragging(w, True)
                released = lambda w=widget: self._set_scrollbar_dragging(w, False)
                widget.sliderPressed.connect(pressed)
                widget.sliderReleased.connect(released)
                state['drag_slots'] = (pressed, released)
            widget.setProperty('translucentui_scrollbar_dragging', widget.isSliderDown())
            rules = scrollbar_css(selector, self._surface_colors, state['scrollbar_extent'])
        else:
            self._disconnect_scrollbar(widget, state)
        stylesheet = state['stylesheet'] + rules
        if widget.styleSheet() != stylesheet:
            widget.setStyleSheet(stylesheet)
        widget.update()

    def _paint_workspace_scrollbar(self, widget, event):
        # Workspace pixels are intentionally opaque. Replace only the scrollbar
        # rectangle with the root UI backdrop, then alpha-compose its two parts.
        ancestor = widget.parentWidget()
        in_workspace = False
        while ancestor is not None:
            if ancestor.inherits('QMdiArea'):
                in_workspace = True
                break
            ancestor = ancestor.parentWidget()
        if not in_workspace:
            return False
        backdrop = widget.window().property('translucentui_backdrop_color')
        if backdrop is None:
            return False
        option = QStyleOptionSlider()
        option.initFrom(widget)
        option.orientation = widget.orientation()
        option.minimum = widget.minimum()
        option.maximum = widget.maximum()
        option.sliderPosition = widget.sliderPosition()
        option.sliderValue = widget.value()
        option.singleStep = widget.singleStep()
        option.pageStep = widget.pageStep()
        option.upsideDown = (widget.invertedAppearance() if widget.orientation() == Qt.Orientation.Vertical
                             else widget.invertedAppearance() != (widget.layoutDirection() == Qt.LayoutDirection.RightToLeft))
        control = QStyle.ComplexControl.CC_ScrollBar
        subcontrol = QStyle.SubControl
        handle = widget.style().subControlRect(control, option, subcontrol.SC_ScrollBarSlider, widget)
        before = widget.style().subControlRect(control, option, subcontrol.SC_ScrollBarSubPage, widget)
        after = widget.style().subControlRect(control, option, subcontrol.SC_ScrollBarAddPage, widget)
        state = 'Pressed' if widget.isSliderDown() else ''
        painter = QPainter(widget)
        painter.setClipRegion(event.region())
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.fillRect(widget.rect(), backdrop)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        track_color = self._surface_colors['ScrollBarTrack' + state + 'Color']
        painter.fillRect(before, track_color)
        painter.fillRect(after, track_color)
        painter.fillRect(handle, self._surface_colors['ScrollBarHandle' + state + 'Color'])
        painter.end()
        return True

    def _clear_scrollbar_background(self, widget, state, host=False):
        if 'scrollbar_background' not in state:
            state['scrollbar_background'] = {
                'autofill': widget.autoFillBackground(),
                'opaque': widget.testAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent),
                'palette': QPalette(widget.palette()),
            }
        if host:
            widget.setProperty('translucentui_scrollbar_host', True)
        # setPalette makes these roles explicit on the scroll-area shell.
        # Copying widget.palette() again would retain the previous theme's
        # Base/Text/etc. and block application palette updates from reaching
        # the layer-list viewport. Rebuild from the current theme each time.
        palette = QPalette(self._palette)
        for group in (GROUP.Active, GROUP.Inactive, GROUP.Disabled):
            if widget.property('translucentui_welcome_view'):
                palette.setColor(group, ROLE.Highlight, self._hover_color)
            # Keep Base on the scroll-area shell so content views retain their
            # configured background; only the redundant Window fill is removed.
            roles = (ROLE.Window,) if host else (ROLE.Window, ROLE.Base, ROLE.Button)
            for role in roles:
                color = palette.color(group, role)
                color.setAlpha(0)
                palette.setColor(group, role, color)
        if widget.palette() != palette:
            widget.setPalette(palette)
        widget.setAutoFillBackground(False)
        widget.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, False)
        widget.update()
        if host and isinstance(widget, QAbstractItemView):
            # Item views paint their contents/background on the viewport,
            # rather than on the scroll-area shell updated above.
            widget.viewport().update()

    def _restore_scrollbar_background(self, widget, state):
        original = state.pop('scrollbar_background', None)
        if original:
            widget.setProperty('translucentui_scrollbar_host', None)
            widget.setPalette(original['palette'])
            widget.setAutoFillBackground(original['autofill'])
            widget.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, original['opaque'])

    def _set_scrollbar_dragging(self, widget, dragging):
        if not self._enabled or not self._scrollbar_colors_enabled:
            return
        widget.setProperty('translucentui_scrollbar_dragging', dragging)
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        widget.update()

    def _disconnect_scrollbar(self, widget, state):
        slots = state.pop('drag_slots', None)
        if slots:
            widget.sliderPressed.disconnect(slots[0])
            widget.sliderReleased.disconnect(slots[1])
        widget.setProperty('translucentui_scrollbar_dragging', None)
        self._restore_scrollbar_background(widget, state)

    def _apply_combobox(self, widget, state):
        fill = QColor(self._palette.color(ROLE.Button))
        fill.setAlphaF(self._combo_opacity)
        selected_text = self._palette.color(ROLE.HighlightedText)
        # Combo popup current rows are its mouse/keyboard navigation feedback.
        selected = self._hover_color
        palette = QPalette(self._palette)
        for group in (GROUP.Active, GROUP.Inactive, GROUP.Disabled):
            clear = QColor(fill)
            clear.setAlpha(0)
            palette.setColor(group, ROLE.Window, clear)
            palette.setColor(group, ROLE.Base, fill)
            palette.setColor(group, ROLE.Button, fill)
        widget.setProperty("translucentui_combo", True)
        widget.setAutoFillBackground(False)
        if widget.palette() != palette:
            widget.setPalette(palette)
        selector = 'QComboBox[translucentui_combo="true"]'
        css = ("\n" + selector + " { background-color: " + rgba(fill)
               + "; border: 1px solid " + rgba(self._surface_color("ComboBoxBorderColor", ROLE.Text)) + "; }\n"
               + selector + ":hover { background-color: " + rgba(self._hover_color) + "; }\n"
               + selector + ":on { background-color: " + rgba(self._surface_color("ComboBoxExpandedBackgroundColor", ROLE.Button)) + "; }\n"
               + selector + ":disabled { background-color: " + rgba(self._surface_color("ComboBoxDisabledBackgroundColor", ROLE.Button)) + "; }\n"
               + selector + "::drop-down { background-color: transparent; border: none; }\n"
               + selector + " QLineEdit { background-color: transparent; border: none; }\n"
               + selector + " QAbstractItemView { selection-background-color: " + rgba(selected)
               + "; selection-color: " + rgba(selected_text) + "; }")
        stylesheet = state["stylesheet"] + css
        if widget.styleSheet() != stylesheet:
            widget.setStyleSheet(stylesheet)
        widget.update()

        # Register the actual view explicitly. Tool-option combos are built on
        # demand; allWidgets()/ancestor classification alone can miss their
        # first popup. Obtain it after styling, which may recreate the delegate.
        view = widget.view()
        self._apply_itemview(view, self._remember(view, 'itemview'))

    def _apply_button(self, widget, state):
        fill = self._palette.color(ROLE.Button)
        if isinstance(widget, QToolButton):
            # Reserve the existing border space, but draw no idle frame or fill.
            # Only toolbox tools keep the template selection tint when checked.
            selector = 'QToolButton[translucentui_translucent_button="true"]'
            checked_rule = ''
            if widget.inherits('KoToolBoxButton'):
                checked_rule = (selector + ':checked { background-color: '
                                + rgba(self._palette.color(ROLE.Highlight)) + '; }\n')
            css = ("\n" + selector
                   + " { background-color: transparent; border: 1px solid transparent; }\n"
                   + checked_rule
                   + selector + ":hover { background-color: "
                   + rgba(self._hover_color) + "; }\n"
                   + selector + ":pressed { background-color: "
                   + rgba(self._surface_color("ButtonActiveBackgroundColor", ROLE.Button)) + "; }\n"
                   + selector + ":disabled { background-color: transparent; }\n"
                   + selector + "::menu-button { background-color: transparent; border: none; }")
        else:
            selector = 'QPushButton[translucentui_translucent_button="true"]'
            active = selector + ":pressed, " + selector + ":checked"
            css = ("\n" + selector + " { background-color: " + rgba(fill)
                   + "; border: 1px solid " + rgba(self._surface_color("ButtonBorderColor", ROLE.ButtonText)) + "; }\n"
                   + selector + ":hover { background-color: " + rgba(self._hover_color)
                   + "; border-color: " + rgba(self._surface_color("ButtonHoverBorderColor", ROLE.Highlight)) + "; }\n"
                   + active + " { background-color: " + rgba(self._surface_color("ButtonActiveBackgroundColor", ROLE.Button))
                   + "; border-color: " + rgba(self._surface_color("ButtonActiveBorderColor", ROLE.Highlight)) + "; }\n"
                   + selector + ":focus { border-color: " + rgba(self._surface_color("ButtonFocusBorderColor", ROLE.Highlight)) + "; }\n"
                   + selector + ":disabled { background-color: " + rgba(self._surface_color("ButtonDisabledBackgroundColor", ROLE.Button)) + "; }")
        widget.setProperty("translucentui_translucent_button", True)
        stylesheet = state["stylesheet"] + css
        if widget.styleSheet() != stylesheet:
            widget.setStyleSheet(stylesheet)
        widget.update()

    def restore(self):
        self._enabled = False
        self._hover_tips.close()
        QToolTip.setPalette(QApplication.palette())
        for state in list(self._states.values()):
            widget = state["widget"]
            try:
                self._restore_scrollbar_background(widget, state)
                if state["kind"] == "slider_spinbox":
                    original = state.pop('slider_palette', None)
                    if original is not None:
                        widget.setPalette(original)
                    for child in widget.findChildren(QWidget):
                        child.update()
                elif state["kind"] == "tooltip":
                    original_mask = state.pop('popup_mask', None)
                    if original_mask is not None:
                        if original_mask.isEmpty():
                            widget.clearMask()
                        else:
                            widget.setMask(original_mask)
                    widget.setProperty('translucentui_tooltip_round', None)
                    original = state.pop('tooltip_palette', None)
                    if original is not None:
                        widget.setPalette(original)
                elif state["kind"] == "dialog_tabs":
                    widget.setProperty("translucentui_dialog_tabs", None)
                elif state["kind"] == "dialog_panel":
                    self._restore_dialog_panel(widget, state)
                elif state["kind"] in ("toolbox", "toolbox_container"):
                    widget.setProperty("translucentui_toolbox_clear", None)
                    widget.setPalette(QPalette())
                    widget.setAutoFillBackground(state["autofill"])
                elif state["kind"] == "scrollbar_host":
                    pass
                elif state["kind"] == "button":
                    widget.setProperty("translucentui_translucent_button", None)
                elif state["kind"] == "itemview":
                    widget.setProperty('translucentui_layer_view', None)
                    delegate = state.pop('layer_text_delegate', None)
                    if delegate is not None and not isdeleted(delegate):
                        if (widget.itemDelegate() is delegate
                                and not isdeleted(delegate.original)):
                            widget.setItemDelegate(delegate.original)
                        delegate.deleteLater()
                    original_palette = state.pop('welcome_palette', None)
                    if original_palette is not None:
                        widget.setPalette(original_palette)
                    widget.setProperty('translucentui_welcome_view', None)
                    delegate = state.pop('combo_delegate', None)
                    if delegate is not None and not isdeleted(delegate):
                        if widget.itemDelegate() is delegate:
                            original = delegate.original
                            widget.setItemDelegate(None if isdeleted(original) else original)
                        delegate.deleteLater()
                    widget.setProperty("translucentui_view_hover", None)
                    widget.setProperty("translucentui_combo_popup", None)
                elif state['kind'] == 'scrollbar':
                    widget.setProperty('translucentui_scrollbar', None)
                    self._disconnect_scrollbar(widget, state)
                elif state["kind"] == "combobox":
                    widget.setProperty("translucentui_combo", None)
                    widget.setPalette(QPalette())
                    widget.setAutoFillBackground(state["autofill"])
                elif state["kind"] == "menubar":
                    widget.setProperty("translucentui_menubar_clear", None)
                    widget.setPalette(QPalette())
                    widget.setAutoFillBackground(state["autofill"])
                else:
                    original_mask = state.pop('popup_mask', None)
                    if original_mask is not None:
                        if original_mask.isEmpty():
                            widget.clearMask()
                        else:
                            widget.setMask(original_mask)
                    widget.setProperty('translucentui_popup_radius', None)
                    widget.setProperty("translucentui_elevated", None)
                    widget.setProperty("translucentui_backdrop_color", None)
                    widget.setPalette(QPalette())
                    widget.setAutoFillBackground(state["autofill"])
                widget.setStyleSheet(state["stylesheet"])
                widget.update()
            except RuntimeError:
                pass

    def stop(self):
        self._enabled = False
        self._hover_tips.close()
        QApplication.instance().removeEventFilter(self)
