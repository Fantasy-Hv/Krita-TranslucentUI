"""Two scrollbar parts, each with idle and dragging colors from the template."""
COLOR_FALLBACKS = {
    'ScrollBarTrackColor': 'Base',
    'ScrollBarTrackPressedColor': 'Base',
    'ScrollBarHandleColor': 'WindowText',
    'ScrollBarHandlePressedColor': 'WindowText',
}


def rgba(color):
    return 'rgba(%d,%d,%d,%d)' % color.getRgb()


def scrollbar_css(selector, colors, extent):
    extent = max(1, int(extent))
    rules = []
    def add(target, declarations):
        rules.append(target + ' { ' + declarations + ' }')
    # Paint the visible track sections explicitly: native page subcontrols can
    # otherwise cover the scrollbar's background. No repeated translucent fill.
    add(selector, 'background: transparent; border: none; margin: 0px; padding: 0px;')
    add(selector + ':vertical', 'width: %dpx;' % extent)
    add(selector + ':horizontal', 'height: %dpx;' % extent)
    add(selector + '::handle:vertical', 'min-height: %dpx;' % extent)
    add(selector + '::handle:horizontal', 'min-width: %dpx;' % extent)
    for part in ('sub-line', 'add-line'):
        add(selector + '::' + part, 'width: 0px; height: 0px; border: none; background: transparent;')
    for direction in ('up', 'down', 'left', 'right'):
        add(selector + '::' + direction + '-arrow', 'image: none; width: 0px; height: 0px;')
    for dragging, state in [('false', ''), ('true', 'Pressed')]:
        target = selector + '[translucentui_scrollbar_dragging="' + dragging + '"]'
        track = rgba(colors['ScrollBarTrack' + state + 'Color'])
        handle = rgba(colors['ScrollBarHandle' + state + 'Color'])
        for part in ('sub-page', 'add-page'):
            add(target + '::' + part, 'background: ' + track + '; border: none;')
        add(target + '::handle', 'background: ' + handle + '; border: none;')
    return '\n' + '\n'.join(rules)
