"""Live Matugen outer UI colors for Krita 5 (Qt 5) and 6 (Qt 6)."""
import configparser
import hashlib
import logging
import os
import sys
from pathlib import Path

from krita import Extension, Krita
try:
    from PyQt5.QtCore import QFileSystemWatcher, QTimer, QMetaObject, Qt
    from PyQt5.QtGui import QBrush, QPalette
    from PyQt5.QtWidgets import QApplication, QMdiArea, QAction
except ImportError:
    from PyQt6.QtCore import QFileSystemWatcher, QTimer, QMetaObject, Qt
    from PyQt6.QtGui import QBrush, QPalette, QAction
    from PyQt6.QtWidgets import QApplication, QMdiArea
from .palette import make_palette, make_flat_palette, read_scheme, read_color, ROLE
from .backdrop import WindowBackdrop
from .surfaces import ElevatedSurfaces
from .appearance import read_appearance
from .loading import WelcomeLoading
from .material import set_material_enabled
from .combo import isdeleted

THEME = "Krita-TranslucentUI"
LOG = logging.getLogger("krita.translucentui")


def _color_scheme_path():
    filename = "Krita-TranslucentUI.colors"
    # Ask Krita for its configured resource directory, which may be customized
    # and differs across platforms. Keep a platform-aware fallback for older
    # Krita builds that do not expose this API to Python.
    try:
        resource_dir = Krita.instance().getAppDataLocation()
        if resource_dir:
            return Path(resource_dir) / "color-schemes" / filename
    except (AttributeError, RuntimeError):
        pass

    if sys.platform == "win32":
        # Krita stores user resources under %APPDATA%/krita on Windows.
        data_home = Path(os.environ.get("APPDATA", str(Path.home() / "AppData/Roaming")))
        return data_home / "krita/color-schemes" / filename
    data_home = Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local/share")))
    return data_home / "krita/color-schemes" / filename


class KritaTranslucentUI(Extension):
    def __init__(self, parent):
        super().__init__(parent)
        self.scheme_path = _color_scheme_path()
        self._digest = None
        self._pending_force = False
        self._last_error = None
        self._watcher = None
        self._stopping = False
        self._backdrops = []
        self._setup_done = False
        self._acrylic_enabled = Krita.instance().readSetting(
            "KritaTranslucentUI", "AcrylicMaterial", "false").strip().lower() == "true"
        self._material_actions = []

    def setup(self):
        if self._setup_done:
            return
        QApplication.instance().aboutToQuit.connect(self._stop)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self._reload)
        self._watcher = QFileSystemWatcher(self)
        self._watcher.fileChanged.connect(self._schedule)
        self._watcher.directoryChanged.connect(self._schedule)
        self._watch_paths()
        # Also recover if the file/directory is briefly removed or a watch is lost.
        self._recovery = QTimer(self)
        self._recovery.setInterval(3000)
        self._recovery.timeout.connect(self._recover)
        self._recovery.start()
        self._surfaces = ElevatedSurfaces(
            self, initial_enabled=Krita.instance().readSetting("theme", "Theme", "") == THEME)
        self._loading = WelcomeLoading(self)
        notifier = Krita.instance().notifier()
        notifier.setActive(True)
        notifier.windowCreated.connect(self._new_window)
        self._setup_done = True

    def createActions(self, window):
        # Enabling a plugin for an existing window can enter createActions
        # before Krita calls setup. Initialize once before connecting signals.
        self.setup()
        # Must run before the native main window is shown. This enables an alpha
        # surface; per-role background colors control opacity, never windowOpacity.
        widget = window.qwindow()
        if not widget.isVisible():
            widget.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            widget.setAutoFillBackground(False)
            backdrop = WindowBackdrop(widget)
            widget.installEventFilter(backdrop)
            self._backdrops.append(backdrop)
            widget.setProperty("translucentui_alpha_prepared", True)
        else:
            LOG.warning("Restart Krita once to initialize the translucent UI surface")
        action = window.createAction("krita_translucentui_reload", "重新加载 Krita-TranslucentUI 配色", "tools/scripts")
        action.triggered.connect(self._manual_reload)
        material_action = window.createAction("translucentui_acrylic_material", "亚克力材质", "tools/scripts")
        material_action.setCheckable(True)
        material_action.setChecked(self._acrylic_enabled)
        material_action.setToolTip("叠加细噪点、柔和渐变与边缘高光；不模糊桌面背景")
        material_action.toggled.connect(self._toggle_acrylic)
        self._material_actions.append(material_action)
        self._watch_theme_menu(window)
        window.themeChanged.connect(self._schedule)
        window.activeViewChanged.connect(self._schedule)
        window.activeViewChanged.connect(
            lambda *_: self._loading.hide_for_window(widget))
        self._digest = None
        self._schedule()

    def _toggle_acrylic(self, enabled):
        self._acrylic_enabled = bool(enabled)
        Krita.instance().writeSetting("KritaTranslucentUI", "AcrylicMaterial",
                                      "true" if enabled else "false")
        # Keep all windows' menu checkmarks in sync without recursive toggles.
        self._material_actions = [action for action in self._material_actions
                                  if not isdeleted(action)]
        for action in self._material_actions:
            if action.isChecked() != self._acrylic_enabled:
                blocked = action.blockSignals(True)
                action.setChecked(self._acrylic_enabled)
                action.blockSignals(blocked)
        set_material_enabled(self._acrylic_enabled and self._selected())
        self._pending_force = True
        self._schedule()

    def _watch_theme_menu(self, window):
        action = window.qwindow().findChild(QAction, "theme_menu")
        if action is not None and action.menu() is not None:
            menu = action.menu()
            if not menu.property("translucentui_watched"):
                menu.triggered.connect(self._schedule)
                menu.setProperty("translucentui_watched", True)

    def _new_window(self):
        for window in Krita.instance().windows():
            self._watch_theme_menu(window)
        self._digest = None
        self._schedule()

    def _watch_paths(self):
        for path in (self.scheme_path.parent, self.scheme_path):
            if path.exists() and str(path) not in self._watcher.files() + self._watcher.directories():
                self._watcher.addPath(str(path))

    def _stop(self):
        if not self._setup_done or self._stopping:
            return
        self._stopping = True
        set_material_enabled(False)
        self._timer.stop()
        self._recovery.stop()
        self._watcher.blockSignals(True)
        self._surfaces.stop()
        self._loading.stop()

    def _schedule(self, *_):
        if self._setup_done and not self._stopping:
            self._timer.start()

    def _recover(self):
        self._watch_paths()
        self._reload()

    def _selected(self):
        # The checked native menu action is authoritative, even before kritarc syncs.
        action = Krita.instance().action("theme_menu")
        if action is not None and action.menu() is not None:
            checked = [a for a in action.menu().actions() if a.isChecked()]
            if checked:
                return checked[0].text().replace("&", "") == THEME
        return Krita.instance().readSetting("theme", "Theme", "") == THEME

    def _manual_reload(self, *_):
        action = Krita.instance().action("theme_menu")
        if action is not None and action.menu() is not None:
            for candidate in action.menu().actions():
                if candidate.text().replace("&", "") == THEME:
                    candidate.trigger()
                    break
        self._pending_force = True
        self._schedule()

    def _restore_flat_windows(self):
        set_material_enabled(False)
        self._surfaces.restore()
        for window in Krita.instance().windows():
            widget = window.qwindow()
            if widget.property("translucentui_flattened"):
                widget.setProperty("translucentui_backdrop_color", None)
                widget.setProperty("translucentui_flattened", False)
                widget.setPalette(QPalette())
                widget.update()

    def _reload(self):
        if self._stopping:
            return
        self._watch_paths()
        if not self._selected():
            self._restore_flat_windows()
            self._digest = None
            return
        set_material_enabled(self._acrylic_enabled)
        windows = Krita.instance().windows()
        if not windows:
            return
        try:
            data = self.scheme_path.read_bytes()
            digest = hashlib.sha256(data).digest()
            colors, canvas, workspace = read_scheme(data.decode("utf-8"))
            options = configparser.ConfigParser(interpolation=None)
            options.read_string(data.decode("utf-8"))
            flattened = options.getboolean("Krita-TranslucentUI", "FlattenBackgrounds", fallback=False)
            elevated = options.getboolean("Krita-TranslucentUI", "ElevatedPopups", fallback=flattened)
            popup_color = read_color(options.get("Krita-TranslucentUI", "PopupBackgroundColor", fallback=options.get("Colors:Tooltip", "BackgroundNormal")))
            popup_opacity = options.getfloat("Krita-TranslucentUI", "PopupOpacity", fallback=popup_color.alphaF())
            dialog_opacity = options.getfloat("Krita-TranslucentUI", "DialogOpacity", fallback=popup_color.alphaF())
            combo_opacity = options.getfloat("Krita-TranslucentUI", "ComboBoxOpacity", fallback=colors["Button"].alphaF())
            appearance = read_appearance(options, colors)
            scrollbar_colors_enabled = all(options.has_option('Krita-TranslucentUI', key) for key in ('ScrollBarTrackColor', 'ScrollBarTrackPressedColor', 'ScrollBarHandleColor', 'ScrollBarHandlePressedColor'))
            hover_color = appearance["surface_colors"]["HoverBackgroundColor"]
            if not (0 <= popup_opacity <= 1 and 0 <= dialog_opacity <= 1 and 0 <= combo_opacity <= 1):
                raise ValueError("Popup, dialog and combo opacity must be between 0 and 1")
            app = QApplication.instance()
            unchanged = all(app.palette().color(getattr(ROLE, name)) == color
                            for name, color in colors.items() if hasattr(ROLE, name))
            if flattened:
                unchanged = unchanged and all(
                    window.qwindow().property("translucentui_flattened")
                    and window.qwindow().palette().color(ROLE.Window).alpha() == 0
                    for window in windows)
            if digest == self._digest and unchanged and not self._pending_force:
                return
            # Validate the entire file before changing any live state.
            palette = make_palette(app.palette(), colors, appearance)
            app.setProperty("KDE_COLOR_SCHEME_PATH", str(self.scheme_path))
            app.setPalette(palette)
            self._loading.configure(palette, appearance["surface_colors"]["PopupBorderColor"],
                                    appearance["popup_corner_radius"])
            if not elevated:
                self._surfaces.restore()
            api = Krita.instance()
            rgb = ",".join(str(v) for v in canvas.getRgb()[:3])
            if api.readSetting("", "canvasBorderColor", "") != rgb:
                api.writeSetting("", "canvasBorderColor", rgb)
            # UI workspace only. No document, layer, checkerboard or ICC mutation.
            for window in windows:
                widget = window.qwindow()
                if flattened:
                    widget.setProperty("translucentui_backdrop_color", colors["Window"])
                    widget.setProperty("translucentui_flattened", True)
                    widget.setPalette(make_flat_palette(palette))
                elif widget.property("translucentui_flattened"):
                    widget.setProperty("translucentui_backdrop_color", None)
                    widget.setProperty("translucentui_flattened", False)
                    widget.setPalette(QPalette())
                for mdi in widget.findChildren(QMdiArea):
                    mdi.setBackground(QBrush(workspace))
                    # QMdiArea paints the workspace tint once using its brush.
                    # Keep descendant painting surfaces opaque, but do not let
                    # the viewport prefill an opaque copy underneath that tint.
                    viewport = mdi.viewport()
                    canvas_palette = viewport.palette()
                    opaque_workspace = read_color(",".join(str(v) for v in workspace.getRgb()[:3]))
                    for group in (canvas_palette.ColorGroup.Active, canvas_palette.ColorGroup.Inactive, canvas_palette.ColorGroup.Disabled):
                        canvas_palette.setColor(group, ROLE.Window, opaque_workspace)
                        canvas_palette.setColor(group, ROLE.Base, opaque_workspace)
                    viewport.setPalette(canvas_palette)
                    viewport.setAutoFillBackground(False)
                    viewport.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, False)
                    viewport.update()
                connection = Qt.ConnectionType.DirectConnection
                # Refresh custom dockers/welcome page that listen to this native signal.
                QMetaObject.invokeMethod(widget, "themeChanged", connection)
                widget.update()
            # Welcome-page themeChanged slots replace local stylesheets. Apply
            # plugin hover rules after native theme refresh, not before it.
            if elevated:
                self._surfaces.configure(palette, popup_color, popup_opacity, dialog_opacity, combo_opacity, hover_color, appearance["surface_colors"], scrollbar_colors_enabled, flattened, appearance["popup_corner_radius"], appearance["hidden_layer_text"], appearance["hidden_layer_background"])
            self._digest = digest
            self._pending_force = False
            self._last_error = None
            LOG.info("Applied %s", self.scheme_path)
        except (OSError, ValueError, UnicodeError, KeyError, RuntimeError, configparser.Error) as exc:
            # Partial writes retain the previous palette; watcher/recovery retries.
            message = str(exc)
            if message != self._last_error:
                LOG.warning("Krita-TranslucentUI palette unchanged: %s", message)
                self._last_error = message
