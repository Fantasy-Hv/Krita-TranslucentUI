"""Read appearance settings from the generated theme; no Qt application needed."""
import math
from .palette import read_color
from .scrollbars import COLOR_FALLBACKS

# Missing optional settings inherit palette roles, rather than a fixed theme color.
SURFACE_FALLBACKS = {
    "HoverBackgroundColor": "Highlight",
    "ButtonActiveBackgroundColor": "Button",
    "MenuBarPressedBackgroundColor": "Button",
    "ComboBoxExpandedBackgroundColor": "Button",
    "ButtonDisabledBackgroundColor": "Button",
    "ComboBoxDisabledBackgroundColor": "Button",
    "PopupBorderColor": "WindowText",
    "ComboBoxBorderColor": "Text",
    "ButtonBorderColor": "ButtonText",
    "ButtonHoverBorderColor": "Highlight",
    "ButtonActiveBorderColor": "Highlight",
    "ButtonFocusBorderColor": "Highlight",
}
SHADE_OPERATIONS = {"Light": "lighter", "Midlight": "lighter",
                    "Mid": "darker", "Dark": "darker", "Shadow": "darker"}


def read_appearance(cfg, colors):
    section = "Krita-TranslucentUI"
    surface = {}
    for key, role in SURFACE_FALLBACKS.items():
        value = cfg.get(section, key, fallback="").strip()
        surface[key] = read_color(value) if value else colors[role]
    for key, role in COLOR_FALLBACKS.items():
        value = cfg.get(section, key, fallback='').strip()
        surface[key] = read_color(value) if value else colors[role]
    for key, color_section, option, role in (
            ('TabBackgroundColor', 'Colors:Complementary', 'BackgroundNormal', 'Window'),
            ('TabSelectedBackgroundColor', 'Colors:Selection', 'BackgroundNormal', 'Highlight'),
            ('TabTextColor', 'Colors:Complementary', 'ForegroundNormal', 'WindowText')):
        value = cfg.get(color_section, option, fallback='').strip()
        surface[key] = read_color(value) if value else colors[role]
    guide_value = cfg.get(section, "LayerGroupGuideColor", fallback="").strip()
    if guide_value:
        surface["LayerGroupGuideColor"] = read_color(guide_value)
    ratio = cfg.getfloat(section, "DisabledTextForegroundRatio", fallback=1.0)
    if not math.isfinite(ratio) or not 0 <= ratio <= 1:
        raise ValueError("DisabledTextForegroundRatio must be between 0 and 1")
    shades = {}
    for role, operation in SHADE_OPERATIONS.items():
        key = "Palette" + role + "Factor"
        if cfg.has_option(section, key):
            factor = cfg.getint(section, key)
            if not 1 <= factor <= 1000:
                raise ValueError(key + " must be an integer between 1 and 1000")
            shades[role] = (operation, factor)
    value = cfg.get(section, "AccentColor", fallback="").strip()
    accent = read_color(value) if value else colors["Link"]
    radius = cfg.getfloat(section, "PopupCornerRadius", fallback=8.0)
    if not math.isfinite(radius) or not 0 <= radius <= 64:
        raise ValueError("PopupCornerRadius must be between 0 and 64")
    # Hidden layer text uses the raw secondary-text color, including alpha.
    # General palette text roles intentionally stay opaque, so do not read
    # this override back from the normalized PlaceholderText role.
    hidden_value = cfg.get("Colors:View", "ForegroundInactive", fallback="").strip()
    hidden_text = read_color(hidden_value) if hidden_value else colors["PlaceholderText"]
    hidden_background_value = cfg.get(section, "HiddenLayerBackgroundColor", fallback="").strip()
    if hidden_background_value:
        hidden_background = read_color(hidden_background_value)
    else:
        hidden_background = read_color(cfg.get("Colors:View", "BackgroundNormal"))
        hidden_background.setAlphaF(0.25)
    return {"surface_colors": surface, "disabled_text_ratio": ratio,
            "shade_factors": shades, "accent": accent, "popup_corner_radius": radius,
            "hidden_layer_text": hidden_text,
            "hidden_layer_background": hidden_background}
