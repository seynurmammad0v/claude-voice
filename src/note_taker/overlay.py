"""Overlay windows for Note Taker — fire glow and glass pill.

Communicates via NSNotificationCenter — never import hotkey, recorder,
transcriber, paster, or menubar from this module.
"""

import logging
import random

import objc
from AppKit import (
    NSAnimationContext,
    NSApp,
    NSAppearanceNameDarkAqua,
    NSBackingStoreBuffered,
    NSBorderlessWindowMask,
    NSColor,
    NSFloatingWindowLevel,
    NSFont,
    NSFontWeightMedium,
    NSMakeRect,
    NSNotificationCenter,
    NSNonactivatingPanelMask,
    NSObject,
    NSPanel,
    NSScreen,
    NSTextField,
    NSUserDefaults,
    NSView,
    NSVisualEffectBlendingModeBehindWindow,
    NSVisualEffectView,
    NSWindowCollectionBehaviorCanJoinAllSpaces,
    NSWindowCollectionBehaviorFullScreenAuxiliary,
    NSWindow,
    NSWorkspace,
)
from Quartz import (
    CABasicAnimation,
    CAGradientLayer,
    CAMediaTimingFunction,
    CIFilter,
    kCAMediaTimingFunctionEaseInEaseOut,
)

from note_taker.state import AppState, STATE_CHANGED_NOTIFICATION
from note_taker import tokens

logger = logging.getLogger(__name__)

AUDIO_LEVEL_NOTIFICATION = "com.note-taker.audioLevel"


# =====================================================================
# FireGlowWindow — fullscreen fire glow columns
# =====================================================================


class FireGlowWindow(NSObject):
    """Fullscreen transparent window that renders a fire glow effect during recording."""

    def initWithStateManager_(self, state_manager):
        self = objc.super(FireGlowWindow, self).init()
        if self is None:
            return None

        self._state_manager = state_manager
        self._shutting_down = False
        self._visible = False
        self._window = None
        self._columns = []
        self._reduce_motion = False

        # Check initial reduce-motion setting
        try:
            ws = NSWorkspace.sharedWorkspace()
            self._reduce_motion = bool(
                ws.accessibilityDisplayShouldReduceMotion()
            )
            ws.notificationCenter().addObserver_selector_name_object_(
                self,
                objc.selector(self.handleAccessibilityChanged_, signature=b"v@:@"),
                "NSWorkspaceAccessibilityDisplayOptionsDidChangeNotification",
                None,
            )
        except Exception:
            logger.debug("Could not check Reduce Motion setting")

        return self

    # ------------------------------------------------------------------
    # Public show/hide (called by OverlayController)
    # ------------------------------------------------------------------

    def show(self, on_complete=None):
        """Show the fire glow window with fade-in. Calls on_complete when done."""
        if self._shutting_down or self._visible:
            if on_complete:
                on_complete()
            return

        self._ensure_window()
        if self._window is None:
            if on_complete:
                on_complete()
            return

        self._build_columns()
        self._visible = True

        if self._reduce_motion:
            self._window.setAlphaValue_(1.0)
            self._window.orderFront_(None)
            if on_complete:
                on_complete()
        else:
            self._window.setAlphaValue_(0.0)
            self._window.orderFront_(None)
            NSAnimationContext.beginGrouping()
            ctx = NSAnimationContext.currentContext()
            ctx.setDuration_(tokens.FIRE_GLOW_APPEAR_DURATION)
            if on_complete:
                ctx.setCompletionHandler_(on_complete)
            self._window.animator().setAlphaValue_(1.0)
            NSAnimationContext.endGrouping()

    def hide(self, on_complete=None):
        """Hide the fire glow window with fade-out. Calls on_complete when done."""
        if not self._visible or self._shutting_down:
            if on_complete:
                on_complete()
            return

        self._visible = False

        if self._window is None:
            if on_complete:
                on_complete()
            return

        if self._reduce_motion:
            self._window.setAlphaValue_(0.0)
            self._window.orderOut_(None)
            self._cleanup_columns()
            if on_complete:
                on_complete()
        else:
            NSAnimationContext.beginGrouping()
            ctx = NSAnimationContext.currentContext()
            ctx.setDuration_(tokens.FIRE_GLOW_DISAPPEAR_DURATION)

            def _on_done():
                self._cleanup_columns()
                if self._window is not None:
                    self._window.orderOut_(None)
                if on_complete:
                    on_complete()

            ctx.setCompletionHandler_(_on_done)
            self._window.animator().setAlphaValue_(0.0)
            NSAnimationContext.endGrouping()

    # ------------------------------------------------------------------
    # Notification handlers
    # ------------------------------------------------------------------

    def handleAccessibilityChanged_(self, notification):
        """Handle Reduce Motion setting change at runtime."""
        if self._shutting_down:
            return
        try:
            ws = NSWorkspace.sharedWorkspace()
            self._reduce_motion = bool(
                ws.accessibilityDisplayShouldReduceMotion()
            )
            if self._visible:
                self._rebuild_columns()
        except Exception:
            logger.debug("Could not update Reduce Motion setting")

    # ------------------------------------------------------------------
    # Dark/light mode
    # ------------------------------------------------------------------

    def _is_dark_mode(self):
        try:
            appearance = NSApp.effectiveAppearance()
            best = appearance.bestMatchFromAppearancesWithNames_(
                [NSAppearanceNameDarkAqua]
            )
            return best == NSAppearanceNameDarkAqua
        except Exception:
            return True

    def _get_base_opacity(self):
        if self._is_dark_mode():
            return tokens.GLOW_COLOR[3]
        return tokens.GLOW_COLOR_LIGHT[3]

    # ------------------------------------------------------------------
    # Window creation and column rendering
    # ------------------------------------------------------------------

    def _ensure_window(self):
        if self._window is not None:
            return

        screen = NSScreen.mainScreen()
        if screen is None:
            screens = NSScreen.screens()
            if screens:
                screen = screens[0]
            else:
                logger.error("No screens available for fire glow window")
                return

        frame = screen.frame()
        self._window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            frame, NSBorderlessWindowMask, NSBackingStoreBuffered, False,
        )
        self._window.setLevel_(NSFloatingWindowLevel)
        self._window.setOpaque_(False)
        self._window.setBackgroundColor_(NSColor.clearColor())
        self._window.setIgnoresMouseEvents_(True)
        self._window.setCollectionBehavior_(
            NSWindowCollectionBehaviorCanJoinAllSpaces
            | NSWindowCollectionBehaviorFullScreenAuxiliary
        )
        self._window.setAlphaValue_(0.0)

    def _build_columns(self):
        self._columns = []

        screen = NSScreen.mainScreen()
        if screen is None:
            screens = NSScreen.screens()
            if screens:
                screen = screens[0]
            else:
                logger.error("No screens available for building columns")
                return

        frame = screen.frame()
        screen_w = frame[1][0]
        screen_h = frame[1][1]
        content_view = self._window.contentView()
        base_opacity = self._get_base_opacity()

        if self._reduce_motion:
            col_height = screen_h * tokens.FIRE_GLOW_REDUCED_MOTION_HEIGHT_PCT
        else:
            col_height = screen_h * 0.7

        for i in range(tokens.FIRE_GLOW_COLUMNS):
            col_width = screen_w * random.uniform(
                tokens.FIRE_GLOW_COLUMN_MIN_WIDTH_PCT,
                tokens.FIRE_GLOW_COLUMN_MAX_WIDTH_PCT,
            )
            x_pos = (screen_w / tokens.FIRE_GLOW_COLUMNS) * i - col_width * 0.15

            col_view = NSView.alloc().initWithFrame_(
                ((x_pos, 0), (col_width, col_height))
            )
            col_view.setWantsLayer_(True)

            gradient = CAGradientLayer.alloc().init()
            start_color = NSColor.colorWithRed_green_blue_alpha_(
                tokens.GRADIENT_START[0], tokens.GRADIENT_START[1],
                tokens.GRADIENT_START[2], base_opacity,
            ).CGColor()
            end_color = NSColor.colorWithRed_green_blue_alpha_(
                tokens.GRADIENT_END[0], tokens.GRADIENT_END[1],
                tokens.GRADIENT_END[2], tokens.GRADIENT_END[3],
            ).CGColor()
            gradient.setColors_([start_color, end_color])
            gradient.setStartPoint_((0.5, 0.0))
            gradient.setEndPoint_((0.5, 1.0))
            gradient.setFrame_(((0, 0), (col_width, col_height)))
            col_view.layer().addSublayer_(gradient)

            try:
                blur = CIFilter.filterWithName_("CIGaussianBlur")
                blur.setDefaults()
                blur.setValue_forKey_(tokens.FIRE_GLOW_BLUR, "inputRadius")
                gradient.setFilters_([blur])
            except Exception:
                logger.debug("Could not apply blur filter to column")

            col_entry = {"view": col_view, "layer": gradient, "animation": None}

            if not self._reduce_motion:
                duration = random.uniform(
                    tokens.FIRE_GLOW_ANIM_MIN_DURATION,
                    tokens.FIRE_GLOW_ANIM_MAX_DURATION,
                )
                anim = CABasicAnimation.animationWithKeyPath_("bounds.size.height")
                anim.setFromValue_(screen_h * 0.4)
                anim.setToValue_(screen_h * 0.75)
                anim.setDuration_(duration)
                anim.setTimingFunction_(
                    CAMediaTimingFunction.functionWithName_(
                        kCAMediaTimingFunctionEaseInEaseOut
                    )
                )
                anim.setAutoreverses_(True)
                anim.setRepeatCount_(float("inf"))
                gradient.addAnimation_forKey_(anim, "heightPulse")
                col_entry["animation"] = anim

            content_view.addSubview_(col_view)
            self._columns.append(col_entry)

    def _rebuild_columns(self):
        if self._window is None:
            return
        for col in self._columns:
            col["view"].removeFromSuperview()
        self._columns = []
        self._build_columns()

    def _cleanup_columns(self):
        if self._window is None:
            return
        for col in self._columns:
            try:
                col["view"].removeFromSuperview()
            except Exception:
                pass
        self._columns = []

    # ------------------------------------------------------------------
    # Shutdown
    # ------------------------------------------------------------------

    def shutdown(self):
        self._shutting_down = True

        try:
            ws = NSWorkspace.sharedWorkspace()
            ws.notificationCenter().removeObserver_name_object_(
                self,
                "NSWorkspaceAccessibilityDisplayOptionsDidChangeNotification",
                None,
            )
        except Exception:
            pass

        if self._visible:
            self._visible = False
            self._cleanup_columns()

        if self._window is not None:
            self._window.orderOut_(None)
            self._window = None


# =====================================================================
# GlassPillPanel — translucent pill overlay with recording indicators
# =====================================================================


class GlassPillPanel(NSObject):
    """Glass pill overlay showing recording state, waveform, and instructions."""

    def initWithStateManager_(self, state_manager):
        self = objc.super(GlassPillPanel, self).init()
        if self is None:
            return None

        self._state_manager = state_manager
        self._shutting_down = False
        self._visible = False
        self._panel = None
        self._reduce_motion = False
        self._current_state = None  # "recording" or "transcribing"

        # UI elements
        self._dot_view = None
        self._waveform_bars = []
        self._text_field = None
        self._badge_field = None
        self._spinner_view = None
        self._content_view = None
        self._audio_registered = False

        # Check reduce-motion
        try:
            ws = NSWorkspace.sharedWorkspace()
            self._reduce_motion = bool(
                ws.accessibilityDisplayShouldReduceMotion()
            )
            ws.notificationCenter().addObserver_selector_name_object_(
                self,
                objc.selector(self.handleAccessibilityChanged_, signature=b"v@:@"),
                "NSWorkspaceAccessibilityDisplayOptionsDidChangeNotification",
                None,
            )
        except Exception:
            logger.debug("Could not check Reduce Motion setting")

        # Read trigger key for badge
        try:
            self._trigger_key = (
                NSUserDefaults.standardUserDefaults().stringForKey_("triggerKey")
                or "option"
            )
        except Exception:
            self._trigger_key = "option"

        return self

    # ------------------------------------------------------------------
    # Public API (called by OverlayController)
    # ------------------------------------------------------------------

    def show(self, on_complete=None):
        """Show the pill with fade-in."""
        if self._shutting_down or self._visible:
            if on_complete:
                on_complete()
            return

        self._ensure_panel()
        if self._panel is None:
            if on_complete:
                on_complete()
            return

        self._build_recording_ui()
        self._current_state = "recording"
        self._visible = True

        # Register for audio level notifications
        self._register_audio_observer()

        if self._reduce_motion:
            self._panel.setAlphaValue_(1.0)
            self._panel.orderFront_(None)
            if on_complete:
                on_complete()
        else:
            self._panel.setAlphaValue_(0.0)
            self._panel.orderFront_(None)
            NSAnimationContext.beginGrouping()
            ctx = NSAnimationContext.currentContext()
            ctx.setDuration_(tokens.OVERLAY_APPEAR_DURATION)
            if on_complete:
                ctx.setCompletionHandler_(on_complete)
            self._panel.animator().setAlphaValue_(1.0)
            NSAnimationContext.endGrouping()

    def hide(self, on_complete=None):
        """Hide the pill with fade-out."""
        if not self._visible or self._shutting_down:
            if on_complete:
                on_complete()
            return

        self._visible = False

        # Unregister audio level observer
        self._unregister_audio_observer()

        if self._panel is None:
            if on_complete:
                on_complete()
            return

        if self._reduce_motion:
            self._panel.setAlphaValue_(0.0)
            self._panel.orderOut_(None)
            self._cleanup_ui()
            if on_complete:
                on_complete()
        else:
            NSAnimationContext.beginGrouping()
            ctx = NSAnimationContext.currentContext()
            ctx.setDuration_(tokens.OVERLAY_DISAPPEAR_DURATION)

            def _on_done():
                if self._panel is not None:
                    self._panel.orderOut_(None)
                self._cleanup_ui()
                if on_complete:
                    on_complete()

            ctx.setCompletionHandler_(_on_done)
            self._panel.animator().setAlphaValue_(0.0)
            NSAnimationContext.endGrouping()

    def update_state(self, new_state):
        """Update pill contents for state change (instant, no fade)."""
        if not self._visible or self._shutting_down:
            return

        if new_state == AppState.TRANSCRIBING.value:
            self._switch_to_transcribing()
        elif new_state == AppState.RECORDING.value:
            self._switch_to_recording()

    # ------------------------------------------------------------------
    # Notification handlers
    # ------------------------------------------------------------------

    def handleAudioLevel_(self, notification):
        """Update waveform bars from audio level notification."""
        if self._shutting_down or not self._visible:
            return
        if self._current_state != "recording":
            return
        info = notification.userInfo()
        if info is None:
            return
        level = float(info.get("level", 0.0))
        self._update_waveform(level)

    def handleAccessibilityChanged_(self, notification):
        """Handle Reduce Motion setting change at runtime."""
        if self._shutting_down:
            return
        try:
            ws = NSWorkspace.sharedWorkspace()
            self._reduce_motion = bool(
                ws.accessibilityDisplayShouldReduceMotion()
            )
            self._rebuild_pill_animations()
        except Exception:
            logger.debug("Could not update Reduce Motion setting")

    # ------------------------------------------------------------------
    # Panel creation
    # ------------------------------------------------------------------

    def _ensure_panel(self):
        if self._panel is not None:
            return

        screen = NSScreen.mainScreen()
        if screen is None:
            screens = NSScreen.screens()
            if screens:
                screen = screens[0]
            else:
                logger.error("No screens available for glass pill panel")
                return

        screen_frame = screen.frame()
        screen_origin_x = screen_frame[0][0]
        screen_origin_y = screen_frame[0][1]
        screen_w = screen_frame[1][0]
        pill_w = tokens.OVERLAY_WIDTH
        pill_h = tokens.OVERLAY_HEIGHT
        pill_x = screen_origin_x + (screen_w - pill_w) / 2
        pill_y = screen_origin_y + tokens.PILL_BOTTOM_MARGIN

        pill_frame = NSMakeRect(pill_x, pill_y, pill_w, pill_h)

        self._panel = NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            pill_frame,
            NSBorderlessWindowMask | NSNonactivatingPanelMask,
            NSBackingStoreBuffered,
            False,
        )
        self._panel.setLevel_(NSFloatingWindowLevel)
        self._panel.setOpaque_(False)
        self._panel.setBackgroundColor_(NSColor.clearColor())
        self._panel.setIgnoresMouseEvents_(True)
        self._panel.setCollectionBehavior_(
            NSWindowCollectionBehaviorCanJoinAllSpaces
            | NSWindowCollectionBehaviorFullScreenAuxiliary
        )
        self._panel.setAlphaValue_(0.0)

        # Glass material via NSVisualEffectView
        effect_view = NSVisualEffectView.alloc().initWithFrame_(
            NSMakeRect(0, 0, pill_w, pill_h)
        )
        effect_view.setBlendingMode_(NSVisualEffectBlendingModeBehindWindow)
        effect_view.setWantsLayer_(True)
        effect_view.layer().setCornerRadius_(tokens.OVERLAY_CORNER_RADIUS)
        effect_view.layer().setMasksToBounds_(True)
        self._panel.setContentView_(effect_view)
        self._content_view = effect_view

    # ------------------------------------------------------------------
    # Recording state UI
    # ------------------------------------------------------------------

    def _build_recording_ui(self):
        """Build the recording state layout: dot, waveform, text, badge."""
        if self._content_view is None:
            return

        pad_h = tokens.OVERLAY_PADDING_H
        pill_h = tokens.OVERLAY_HEIGHT
        x_cursor = pad_h

        # Recording dot
        dot_size = tokens.RECORDING_DOT_SIZE
        dot_y = (pill_h - dot_size) / 2
        self._dot_view = NSView.alloc().initWithFrame_(
            NSMakeRect(x_cursor, dot_y, dot_size, dot_size)
        )
        self._dot_view.setWantsLayer_(True)
        self._dot_view.layer().setBackgroundColor_(
            NSColor.colorWithRed_green_blue_alpha_(
                *tokens.RECORDING_DOT_COLOR
            ).CGColor()
        )
        self._dot_view.layer().setCornerRadius_(dot_size / 2)

        # Dot pulse animation
        if not self._reduce_motion:
            pulse = CABasicAnimation.animationWithKeyPath_("opacity")
            pulse.setFromValue_(tokens.RECORDING_DOT_PULSE_MIN_OPACITY)
            pulse.setToValue_(1.0)
            pulse.setDuration_(tokens.RECORDING_DOT_PULSE_DURATION)
            pulse.setAutoreverses_(True)
            pulse.setRepeatCount_(float("inf"))
            self._dot_view.layer().addAnimation_forKey_(pulse, "dotPulse")

        self._content_view.addSubview_(self._dot_view)
        x_cursor += dot_size + 10

        # Waveform bars
        self._waveform_bars = []
        bar_w = tokens.WAVEFORM_BAR_WIDTH
        bar_gap = tokens.WAVEFORM_BAR_GAP
        min_h = tokens.WAVEFORM_BAR_MIN_HEIGHT

        for i in range(tokens.WAVEFORM_BAR_COUNT):
            bar_x = x_cursor + i * (bar_w + bar_gap)
            bar_y = (pill_h - min_h) / 2
            bar = NSView.alloc().initWithFrame_(
                NSMakeRect(bar_x, bar_y, bar_w, min_h)
            )
            bar.setWantsLayer_(True)
            bar.layer().setBackgroundColor_(
                NSColor.colorWithRed_green_blue_alpha_(
                    *tokens.WAVEFORM_ACTIVE
                ).CGColor()
            )
            bar.layer().setCornerRadius_(bar_w / 2)
            self._content_view.addSubview_(bar)
            self._waveform_bars.append(bar)

        waveform_total_w = tokens.WAVEFORM_BAR_COUNT * (bar_w + bar_gap) - bar_gap
        x_cursor += waveform_total_w + 12

        # Instruction text
        text_w = tokens.OVERLAY_WIDTH - x_cursor - pad_h - 70  # Reserve space for badge
        text_y = (pill_h - tokens.INSTRUCTION_FONT_SIZE - 4) / 2
        self._text_field = NSTextField.labelWithString_("Speak now...")
        self._text_field.setFrame_(NSMakeRect(x_cursor, text_y, text_w, 20))
        self._text_field.setFont_(
            NSFont.systemFontOfSize_(tokens.INSTRUCTION_FONT_SIZE)
        )
        self._text_field.setTextColor_(
            NSColor.colorWithRed_green_blue_alpha_(*tokens.OVERLAY_TEXT)
        )
        self._text_field.setBezeled_(False)
        self._text_field.setDrawsBackground_(False)
        self._text_field.setEditable_(False)
        self._text_field.setSelectable_(False)
        self._content_view.addSubview_(self._text_field)
        x_cursor += text_w + 6

        # Hotkey badge
        badge_text = self._trigger_key.upper()
        badge_w = max(len(badge_text) * 8 + 12, 40)
        badge_h = 20
        badge_y = (pill_h - badge_h) / 2
        badge_x = tokens.OVERLAY_WIDTH - pad_h - badge_w

        self._badge_field = NSTextField.labelWithString_(badge_text)
        self._badge_field.setFrame_(NSMakeRect(badge_x, badge_y, badge_w, badge_h))
        badge_font = NSFont.fontWithName_size_(
            tokens.HOTKEY_BADGE_FONT, tokens.HOTKEY_BADGE_FONT_SIZE
        )
        if badge_font is None:
            badge_font = NSFont.systemFontOfSize_weight_(
                tokens.HOTKEY_BADGE_FONT_SIZE, NSFontWeightMedium
            )
        self._badge_field.setFont_(badge_font)
        self._badge_field.setTextColor_(
            NSColor.colorWithRed_green_blue_alpha_(
                1.0, 1.0, 1.0, tokens.HOTKEY_BADGE_TEXT_OPACITY
            )
        )
        self._badge_field.setAlignment_(1)  # NSTextAlignmentCenter
        self._badge_field.setBezeled_(False)
        self._badge_field.setDrawsBackground_(True)
        self._badge_field.setBackgroundColor_(
            NSColor.colorWithRed_green_blue_alpha_(
                1.0, 1.0, 1.0, tokens.HOTKEY_BADGE_BG_OPACITY
            )
        )
        self._badge_field.setWantsLayer_(True)
        self._badge_field.layer().setCornerRadius_(tokens.HOTKEY_BADGE_CORNER_RADIUS)
        self._badge_field.layer().setMasksToBounds_(True)
        self._content_view.addSubview_(self._badge_field)

    def _update_waveform(self, level):
        """Update waveform bar heights based on audio level (0.0–1.0)."""
        min_h = tokens.WAVEFORM_BAR_MIN_HEIGHT
        max_h = tokens.WAVEFORM_BAR_MAX_HEIGHT
        pill_h = tokens.OVERLAY_HEIGHT

        for i, bar in enumerate(self._waveform_bars):
            # Vary each bar for organic feel — center bars taller, edges shorter
            center = (tokens.WAVEFORM_BAR_COUNT - 1) / 2.0
            dist = abs(i - center) / center  # 0.0 at center, 1.0 at edges
            variance = 1.0 - 0.4 * dist  # 1.0 at center, 0.6 at edges
            bar_h = min_h + (max_h - min_h) * level * variance
            bar_h = max(min_h, min(max_h, bar_h))
            bar_y = (pill_h - bar_h) / 2

            frame = bar.frame()
            bar.setFrame_(NSMakeRect(frame[0][0], bar_y, frame[1][0], bar_h))

    # ------------------------------------------------------------------
    # Transcribing state
    # ------------------------------------------------------------------

    def _switch_to_transcribing(self):
        """Swap recording indicators for transcribing state (instant)."""
        if self._current_state == "transcribing":
            return
        self._current_state = "transcribing"

        # Unregister audio level
        self._unregister_audio_observer()

        # Hide recording dot
        if self._dot_view is not None:
            self._dot_view.setHidden_(True)
            self._dot_view.layer().removeAllAnimations()

        # Set waveform bars to idle/flat
        for bar in self._waveform_bars:
            bar.layer().setBackgroundColor_(
                NSColor.colorWithRed_green_blue_alpha_(
                    *tokens.WAVEFORM_IDLE
                ).CGColor()
            )
            frame = bar.frame()
            bar_y = (tokens.OVERLAY_HEIGHT - tokens.WAVEFORM_BAR_MIN_HEIGHT) / 2
            bar.setFrame_(NSMakeRect(
                frame[0][0], bar_y, frame[1][0], tokens.WAVEFORM_BAR_MIN_HEIGHT
            ))

        # Update text with pulsing animation as spinner indicator
        if self._text_field is not None:
            self._text_field.setStringValue_("Transcribing...")
            self._text_field.setFont_(
                NSFont.systemFontOfSize_(tokens.STATE_INDICATOR_FONT_SIZE)
            )
            if not self._reduce_motion:
                self._text_field.setWantsLayer_(True)
                text_pulse = CABasicAnimation.animationWithKeyPath_("opacity")
                text_pulse.setFromValue_(0.4)
                text_pulse.setToValue_(1.0)
                text_pulse.setDuration_(1.0)
                text_pulse.setAutoreverses_(True)
                text_pulse.setRepeatCount_(float("inf"))
                self._text_field.layer().addAnimation_forKey_(text_pulse, "textPulse")

    def _switch_to_recording(self):
        """Restore recording indicators (used if state reverts)."""
        if self._current_state == "recording":
            return
        self._current_state = "recording"

        # Re-register audio level
        self._register_audio_observer()

        # Show recording dot
        if self._dot_view is not None:
            self._dot_view.setHidden_(False)
            if not self._reduce_motion:
                pulse = CABasicAnimation.animationWithKeyPath_("opacity")
                pulse.setFromValue_(tokens.RECORDING_DOT_PULSE_MIN_OPACITY)
                pulse.setToValue_(1.0)
                pulse.setDuration_(tokens.RECORDING_DOT_PULSE_DURATION)
                pulse.setAutoreverses_(True)
                pulse.setRepeatCount_(float("inf"))
                self._dot_view.layer().addAnimation_forKey_(pulse, "dotPulse")

        # Restore waveform colors
        for bar in self._waveform_bars:
            bar.layer().setBackgroundColor_(
                NSColor.colorWithRed_green_blue_alpha_(
                    *tokens.WAVEFORM_ACTIVE
                ).CGColor()
            )

        # Update text
        if self._text_field is not None:
            self._text_field.setStringValue_("Speak now...")
            self._text_field.setFont_(
                NSFont.systemFontOfSize_(tokens.INSTRUCTION_FONT_SIZE)
            )

    # ------------------------------------------------------------------
    # Cleanup
    # ------------------------------------------------------------------

    def _register_audio_observer(self):
        """Register for audio level notifications (idempotent)."""
        if self._audio_registered:
            return
        center = NSNotificationCenter.defaultCenter()
        center.addObserver_selector_name_object_(
            self,
            objc.selector(self.handleAudioLevel_, signature=b"v@:@"),
            AUDIO_LEVEL_NOTIFICATION,
            None,
        )
        self._audio_registered = True

    def _unregister_audio_observer(self):
        """Unregister audio level notifications (idempotent)."""
        if not self._audio_registered:
            return
        center = NSNotificationCenter.defaultCenter()
        center.removeObserver_name_object_(
            self, AUDIO_LEVEL_NOTIFICATION, None
        )
        self._audio_registered = False

    def _rebuild_pill_animations(self):
        """Rebuild dot pulse and waveform state based on current reduce_motion."""
        if not self._visible:
            return
        if self._current_state == "recording" and self._dot_view is not None:
            self._dot_view.layer().removeAllAnimations()
            if not self._reduce_motion:
                pulse = CABasicAnimation.animationWithKeyPath_("opacity")
                pulse.setFromValue_(tokens.RECORDING_DOT_PULSE_MIN_OPACITY)
                pulse.setToValue_(1.0)
                pulse.setDuration_(tokens.RECORDING_DOT_PULSE_DURATION)
                pulse.setAutoreverses_(True)
                pulse.setRepeatCount_(float("inf"))
                self._dot_view.layer().addAnimation_forKey_(pulse, "dotPulse")
        if self._current_state == "transcribing" and self._text_field is not None:
            self._text_field.layer().removeAllAnimations()
            if not self._reduce_motion:
                text_pulse = CABasicAnimation.animationWithKeyPath_("opacity")
                text_pulse.setFromValue_(0.4)
                text_pulse.setToValue_(1.0)
                text_pulse.setDuration_(1.0)
                text_pulse.setAutoreverses_(True)
                text_pulse.setRepeatCount_(float("inf"))
                self._text_field.layer().addAnimation_forKey_(text_pulse, "textPulse")

    def _cleanup_ui(self):
        """Remove all subviews from content view."""
        if self._content_view is None:
            return
        for subview in list(self._content_view.subviews() or []):
            try:
                subview.removeFromSuperview()
            except Exception:
                pass
        self._dot_view = None
        self._waveform_bars = []
        self._text_field = None
        self._badge_field = None
        self._spinner_view = None

    def shutdown(self):
        self._shutting_down = True

        # Remove accessibility observer
        try:
            ws = NSWorkspace.sharedWorkspace()
            ws.notificationCenter().removeObserver_name_object_(
                self,
                "NSWorkspaceAccessibilityDisplayOptionsDidChangeNotification",
                None,
            )
        except Exception:
            pass

        # Remove audio level observer
        self._unregister_audio_observer()

        if self._visible:
            self._visible = False
            self._cleanup_ui()

        if self._panel is not None:
            self._panel.orderOut_(None)
            self._panel = None


# =====================================================================
# OverlayController — coordinates fire glow and glass pill
# =====================================================================


class OverlayController(NSObject):
    """Coordinates staggered entrance/exit of fire glow and glass pill."""

    def initWithStateManager_(self, state_manager):
        self = objc.super(OverlayController, self).init()
        if self is None:
            return None

        self._state_manager = state_manager
        self._shutting_down = False
        self._active = False  # True when overlays are showing
        self._epoch = 0  # Incremented on each show/hide cycle to invalidate stale callbacks

        self._fire_glow = FireGlowWindow.alloc().initWithStateManager_(state_manager)
        self._pill = GlassPillPanel.alloc().initWithStateManager_(state_manager)

        # Register as THE state observer
        center = NSNotificationCenter.defaultCenter()
        center.addObserver_selector_name_object_(
            self,
            objc.selector(self.handleStateChanged_, signature=b"v@:@"),
            STATE_CHANGED_NOTIFICATION,
            None,
        )

        return self

    # ------------------------------------------------------------------
    # State observation
    # ------------------------------------------------------------------

    def handleStateChanged_(self, notification):
        """Handle state transitions — orchestrate staggered show/hide."""
        if self._shutting_down:
            return
        info = notification.userInfo()
        if info is None:
            return

        new_state = info.get("new")

        if new_state == AppState.RECORDING.value:
            self._show_overlays()
        elif new_state == AppState.TRANSCRIBING.value:
            # Stay visible, update pill contents
            if self._pill is not None:
                self._pill.update_state(new_state)
        elif new_state in (AppState.IDLE.value, AppState.ERROR.value):
            self._hide_overlays()

    # ------------------------------------------------------------------
    # Staggered entrance/exit
    # ------------------------------------------------------------------

    def _show_overlays(self):
        """Staggered entrance: fire glow first, then pill."""
        if self._shutting_down or self._active:
            return
        self._active = True
        self._epoch += 1
        epoch = self._epoch

        if self._fire_glow is not None:
            def _on_glow_done():
                # Fix #2: check epoch to invalidate stale callbacks
                if self._shutting_down or not self._active or self._epoch != epoch:
                    return
                if self._pill is not None:
                    self._pill.show()

            self._fire_glow.show(on_complete=_on_glow_done)

    def _hide_overlays(self):
        """Staggered exit: pill first, then fire glow."""
        if self._shutting_down or not self._active:
            return
        self._active = False
        self._epoch += 1
        epoch = self._epoch

        if self._pill is not None:
            def _on_pill_done():
                # Fix #2: check epoch to invalidate stale callbacks
                if self._shutting_down or self._active or self._epoch != epoch:
                    return
                if self._fire_glow is not None:
                    self._fire_glow.hide()

            self._pill.hide(on_complete=_on_pill_done)

    # ------------------------------------------------------------------
    # Shutdown
    # ------------------------------------------------------------------

    def shutdown(self):
        self._shutting_down = True

        center = NSNotificationCenter.defaultCenter()
        center.removeObserver_name_object_(
            self, STATE_CHANGED_NOTIFICATION, None
        )

        if self._pill is not None:
            self._pill.shutdown()
        if self._fire_glow is not None:
            self._fire_glow.shutdown()
