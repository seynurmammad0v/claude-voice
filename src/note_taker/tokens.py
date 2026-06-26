"""Design tokens for Note Taker UI.

Pure Python constants — no PyObjC imports. Modules that consume tokens
convert to NSColor/CGFloat at point of use. Colors are (R, G, B, A)
tuples with values 0.0–1.0.
"""

# ---------------------------------------------------------------------------
# Color tokens
# ---------------------------------------------------------------------------

OVERLAY_GLASS_BG = (0.15, 0.1, 0.1, 0.65)
GRADIENT_START = (0.85, 0.1, 0.05, 0.9)
GRADIENT_END = (0.85, 0.1, 0.05, 0.0)
GLOW_COLOR = (1.0, 0.2, 0.1, 0.9)
OVERLAY_TEXT = (1.0, 1.0, 1.0, 0.95)
WAVEFORM_ACTIVE = (1.0, 1.0, 1.0, 0.85)
WAVEFORM_IDLE = (1.0, 1.0, 1.0, 0.4)
RECORDING_DOT_COLOR = (1.0, 0.267, 0.267, 1.0)
ICON_IDLE = (1.0, 1.0, 1.0, 0.6)
ICON_RECORDING = (1.0, 0.267, 0.267, 1.0)
ICON_TRANSCRIBING = (1.0, 0.267, 0.267, 1.0)

# Light mode variants
GLOW_COLOR_LIGHT = (1.0, 0.2, 0.1, 0.55)

# ---------------------------------------------------------------------------
# Typography tokens
# ---------------------------------------------------------------------------

INSTRUCTION_FONT_SIZE = 15.0
HOTKEY_BADGE_FONT_SIZE = 12.0
STATE_INDICATOR_FONT_SIZE = 13.0
HOTKEY_BADGE_FONT = "SF Pro"
HOTKEY_BADGE_WEIGHT = "Medium"

# ---------------------------------------------------------------------------
# Animation tokens (seconds)
# ---------------------------------------------------------------------------

OVERLAY_APPEAR_DURATION = 0.2
OVERLAY_DISAPPEAR_DURATION = 0.3
FIRE_GLOW_APPEAR_DURATION = 0.1
FIRE_GLOW_DISAPPEAR_DURATION = 0.4
RECORDING_DOT_PULSE_DURATION = 1.5
MENU_ICON_PULSE_DURATION = 1.5

# ---------------------------------------------------------------------------
# Layout tokens (points)
# ---------------------------------------------------------------------------

OVERLAY_WIDTH = 440.0
OVERLAY_HEIGHT = 46.0
OVERLAY_CORNER_RADIUS = 23.0
OVERLAY_PADDING_H = 16.0
OVERLAY_PADDING_V = 12.0
RECORDING_DOT_SIZE = 8.0
WAVEFORM_BAR_WIDTH = 3.0
WAVEFORM_BAR_GAP = 2.0
WAVEFORM_BAR_COUNT = 7
HOTKEY_BADGE_CORNER_RADIUS = 6.0
HOTKEY_BADGE_BG_OPACITY = 0.15
HOTKEY_BADGE_TEXT_OPACITY = 0.8
WAVEFORM_BAR_MIN_HEIGHT = 4.0
WAVEFORM_BAR_MAX_HEIGHT = 24.0
PILL_BOTTOM_MARGIN = 80.0
RECORDING_DOT_PULSE_MIN_OPACITY = 0.6
MENU_ICON_SIZE = 18.0
MENU_ICON_BAR_WIDTH = 2.5
MENU_ICON_BAR_GAP = 3.0
MENU_ICON_BAR_HEIGHTS = (8.0, 12.0, 6.0)
FIRE_GLOW_COLUMNS = 8
FIRE_GLOW_BLUR = 50.0
FIRE_GLOW_COLUMN_MIN_WIDTH_PCT = 0.26
FIRE_GLOW_COLUMN_MAX_WIDTH_PCT = 0.32
FIRE_GLOW_ANIM_MIN_DURATION = 2.6
FIRE_GLOW_ANIM_MAX_DURATION = 3.8
FIRE_GLOW_REDUCED_MOTION_HEIGHT_PCT = 0.6

# ---------------------------------------------------------------------------
# Error popover tokens
# ---------------------------------------------------------------------------

ERROR_POPOVER_WIDTH = 320.0
ERROR_POPOVER_PADDING = 12.0
ERROR_POPOVER_CORNER_RADIUS = 8.0
ERROR_POPOVER_AUTO_DISMISS_SECONDS = 5.0
ERROR_POPOVER_BG = (0.2, 0.1, 0.1, 0.95)
ERROR_POPOVER_TEXT = (1.0, 1.0, 1.0, 0.95)
ERROR_POPOVER_FONT_SIZE = 13.0
ERROR_POPOVER_FADE_DURATION = 0.2
