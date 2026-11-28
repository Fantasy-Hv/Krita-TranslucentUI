"""Read the KDE-style Matugen scheme without KSharedConfig's palette cache."""
import configparser
import re

try:
    from PyQt5.QtGui import QColor, QPalette
except ImportError:
    from PyQt6.QtGui import QColor, QPalette

ROLE = QPalette.ColorRole
GROUP = QPalette.ColorGroup
MAPPING = {
    "Window": ("Window", "BackgroundNormal"),
    "WindowText": ("Window", "ForegroundNormal"),
    "Base": ("View", "BackgroundNormal"),
    "AlternateBase": ("View", "BackgroundAlternate"),
    "Text": ("View", "ForegroundNormal"),
    "Button": ("Button", "BackgroundNormal"),
    "ButtonText": ("Button", "ForegroundNormal"),
    "Highlight": ("Selection", "BackgroundNormal"),
    "HighlightedText": ("Selection", "ForegroundNormal"),
    "ToolTipBase": ("Tooltip", "BackgroundNormal"),
    "ToolTipText": ("Tooltip", "ForegroundNormal"),
    "Link": ("View", "ForegroundLink"),
    "LinkVisited": ("View", "ForegroundVisited"),
    "PlaceholderText": ("View", "ForegroundInactive"),
}


def read_color(value):
    """Qt/KDE hex order: #RRGGBB or #AARRGGBB; decimal RGBA is also accepted."""
    value = value.strip()
    if re.fullmatch(r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{8})", value):
        return QColor(value)
    if re.fullmatch(r"\d{1,3}\s*,\s*\d{1,3}\s*,\s*\d{1,3}(?:\s*,\s*\d{1,3})?", value):
        channels = [int(v.strip()) for v in value.split(",")]
        if all(0 <= v <= 255 for v in channels):
            return QColor(*channels)
    raise ValueError("Invalid RGB/ARGB color: " + value)


def read_scheme(text):
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read_string(text)
    if cfg.get("General", "Name") != "Krita-TranslucentUI":
        raise ValueError("Unexpected theme name")
    colors = {name: read_color(cfg.get("Colors:" + section, key))
              for name, (section, key) in MAPPING.items()}
    # Foreground and canvas border stay opaque; tooltip backgrounds preserve alpha.
    translucent_roles = {"Window", "Base", "AlternateBase", "Button", "Highlight", "ToolTipBase"}
    for name, color in colors.items():
        if name not in translucent_roles:
            color.setAlpha(255)
    canvas = read_color(cfg.get("Krita-TranslucentUI", "CanvasBorderColor"))
    workspace = read_color(cfg.get("Krita-TranslucentUI", "WorkspaceBackgroundColor"))
    canvas.setAlpha(255)
    return colors, canvas, workspace


def blend(fg, bg, fraction):
    return QColor(*(round(a * fraction + b * (1 - fraction))
                    for a, b in zip(fg.getRgb()[:3], bg.getRgb()[:3])))


def make_palette(base, colors, appearance=None):
    palette = QPalette(base)
    appearance = appearance or {}
    text_roles = {"WindowText", "Text", "ButtonText", "HighlightedText", "Link", "LinkVisited", "PlaceholderText"}
    for group in (GROUP.Active, GROUP.Inactive, GROUP.Disabled):
        for name, color in colors.items():
            role = getattr(ROLE, name, None)
            if role is not None:
                if group == GROUP.Disabled and name in text_roles:
                    color = blend(color, colors["Window"], appearance.get("disabled_text_ratio", 1.0))
                palette.setColor(group, role, color)
        for name, (operation, factor) in appearance.get("shade_factors", {}).items():
            color = getattr(colors["Window"], operation)(factor)
            color.setAlpha(255)
            palette.setColor(group, getattr(ROLE, name), color)
        if hasattr(ROLE, "Accent"):
            palette.setColor(group, ROLE.Accent, appearance.get("accent", colors["Link"]))
    return palette


def make_flat_palette(base):
    palette = QPalette(base)
    for group in (GROUP.Active, GROUP.Inactive, GROUP.Disabled):
        color = palette.color(group, ROLE.Window)
        color.setAlpha(0)
        palette.setColor(group, ROLE.Window, color)
    return palette
