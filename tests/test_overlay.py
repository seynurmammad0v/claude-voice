"""Tests for the overlay module — fire glow, glass pill, and controller."""

import sys
from unittest.mock import MagicMock, patch, call

import pytest

if "Quartz" not in sys.modules:
    sys.modules["Quartz"] = MagicMock()

from note_taker.state import AppState


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_notification(old_state, new_state):
    notif = MagicMock()
    notif.userInfo.return_value = {"old": old_state, "new": new_state}
    return notif


def _make_audio_notification(level):
    notif = MagicMock()
    notif.userInfo.return_value = {"level": level}
    return notif


# ---------------------------------------------------------------------------
# Shared mock context for all overlay classes
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def mock_appkit():
    with patch("note_taker.state.NSNotificationCenter") as mock_nc_cls:
        mock_center = MagicMock()
        mock_nc_cls.defaultCenter.return_value = mock_center
        yield {"notification_center": mock_center}


def _overlay_mocks():
    """Context manager that patches all AppKit/Quartz deps used by overlay.py."""
    return (
        patch("note_taker.overlay.NSNotificationCenter"),
        patch("note_taker.overlay.NSScreen"),
        patch("note_taker.overlay.NSWindow"),
        patch("note_taker.overlay.NSPanel"),
        patch("note_taker.overlay.NSView"),
        patch("note_taker.overlay.NSColor"),
        patch("note_taker.overlay.NSApp"),
        patch("note_taker.overlay.NSWorkspace"),
        patch("note_taker.overlay.NSAnimationContext"),
        patch("note_taker.overlay.CABasicAnimation"),
        patch("note_taker.overlay.CAGradientLayer"),
        patch("note_taker.overlay.CAMediaTimingFunction"),
        patch("note_taker.overlay.CIFilter"),
        patch("note_taker.overlay.NSVisualEffectView"),
        patch("note_taker.overlay.NSTextField"),
        patch("note_taker.overlay.NSFont"),
        patch("note_taker.overlay.NSUserDefaults"),
        patch("note_taker.overlay.NSMakeRect", side_effect=lambda x, y, w, h: ((x, y), (w, h))),
    )


class _MockEnv:
    """Holds all mock references for overlay tests."""

    def __init__(self):
        self.nc = None
        self.screen = None
        self.window = None
        self.panel = None
        self.animator = None
        self.anim_ctx = None
        self.ws = None
        self.nsapp = None
        self.anim = None
        self.content_view = None
        self.effect_view = None
        self.defaults = None


def _setup_mocks(patches):
    """Configure all mock objects and return MockEnv."""
    env = _MockEnv()

    (mock_nc_cls, mock_screen_cls, mock_win_cls, mock_panel_cls,
     mock_view_cls, mock_color_cls, mock_nsapp, mock_ws_cls,
     mock_anim_ctx, mock_ca_anim, mock_ca_grad, mock_ca_timing,
     mock_ci_filter, mock_ve_view, mock_text_field, mock_font,
     mock_defaults_cls, mock_make_rect) = patches

    env.nc = MagicMock()
    mock_nc_cls.defaultCenter.return_value = env.nc

    env.screen = MagicMock()
    env.screen.frame.return_value = ((0, 0), (1920, 1080))
    mock_screen_cls.mainScreen.return_value = env.screen
    mock_screen_cls.screens.return_value = [env.screen]

    env.window = MagicMock()
    mock_win_cls.alloc.return_value.initWithContentRect_styleMask_backing_defer_.return_value = env.window
    env.content_view = MagicMock()
    env.content_view.subviews.return_value = []
    env.window.contentView.return_value = env.content_view
    env.animator = MagicMock()
    env.window.animator.return_value = env.animator

    panel = MagicMock()
    mock_panel_cls.alloc.return_value.initWithContentRect_styleMask_backing_defer_.return_value = panel
    env.panel = panel
    panel_animator = MagicMock()
    panel.animator.return_value = panel_animator
    env.panel_animator = panel_animator

    env.effect_view = MagicMock()
    env.effect_view.subviews.return_value = []
    mock_ve_view.alloc.return_value.initWithFrame_.return_value = env.effect_view

    appearance = MagicMock()
    appearance.bestMatchFromAppearancesWithNames_.return_value = "NSAppearanceNameDarkAqua"
    mock_nsapp.effectiveAppearance.return_value = appearance
    env.nsapp = mock_nsapp

    env.ws = MagicMock()
    env.ws.accessibilityDisplayShouldReduceMotion.return_value = False
    env.ws.notificationCenter.return_value = MagicMock()
    mock_ws_cls.sharedWorkspace.return_value = env.ws

    env.anim = MagicMock()
    mock_ca_anim.animationWithKeyPath_.return_value = env.anim

    mock_ca_grad.alloc.return_value.init.return_value = MagicMock()

    ctx = MagicMock()
    mock_anim_ctx.currentContext.return_value = ctx
    env.anim_ctx = mock_anim_ctx

    env.defaults = MagicMock()
    env.defaults.stringForKey_.return_value = "option"
    mock_defaults_cls.standardUserDefaults.return_value = env.defaults

    # NSTextField.labelWithString_ returns a mock with all needed methods
    text_mock = MagicMock()
    mock_text_field.labelWithString_.return_value = text_mock

    return env


@pytest.fixture
def glow_env(mock_appkit):
    """FireGlowWindow with all mocks."""
    from note_taker.overlay import FireGlowWindow
    mocks = _overlay_mocks()
    started = [m.start() for m in mocks]
    try:
        env = _setup_mocks(started)
        state_mgr = MagicMock()
        env.instance = FireGlowWindow.alloc().initWithStateManager_(state_mgr)
        yield env
    finally:
        for m in mocks:
            m.stop()


@pytest.fixture
def pill_env(mock_appkit):
    """GlassPillPanel with all mocks."""
    from note_taker.overlay import GlassPillPanel
    mocks = _overlay_mocks()
    started = [m.start() for m in mocks]
    try:
        env = _setup_mocks(started)
        state_mgr = MagicMock()
        env.instance = GlassPillPanel.alloc().initWithStateManager_(state_mgr)
        yield env
    finally:
        for m in mocks:
            m.stop()


@pytest.fixture
def ctrl_env(mock_appkit):
    """OverlayController with all mocks."""
    from note_taker.overlay import OverlayController
    mocks = _overlay_mocks()
    started = [m.start() for m in mocks]
    try:
        env = _setup_mocks(started)
        state_mgr = MagicMock()
        env.instance = OverlayController.alloc().initWithStateManager_(state_mgr)
        yield env
    finally:
        for m in mocks:
            m.stop()


# =====================================================================
# FireGlowWindow tests (AC: 1,6 — fire glow behavior preserved)
# =====================================================================


class TestFireGlowWindow:
    def test_init_returns_instance(self, glow_env):
        assert glow_env.instance is not None

    def test_show_creates_window(self, glow_env):
        glow_env.instance.show()
        assert glow_env.instance._visible is True

    def test_show_creates_eight_columns(self, glow_env):
        glow_env.instance.show()
        assert len(glow_env.instance._columns) == 8

    def test_hide_sets_invisible(self, glow_env):
        glow_env.instance.show()
        glow_env.instance.hide()
        assert glow_env.instance._visible is False

    def test_show_calls_on_complete(self, glow_env):
        callback = MagicMock()
        glow_env.instance._reduce_motion = True
        glow_env.instance.show(on_complete=callback)
        callback.assert_called_once()

    def test_hide_calls_on_complete_reduce_motion(self, glow_env):
        callback = MagicMock()
        glow_env.instance._reduce_motion = True
        glow_env.instance.show()
        glow_env.instance.hide(on_complete=callback)
        callback.assert_called_once()

    def test_shutdown_sets_flag(self, glow_env):
        glow_env.instance.shutdown()
        assert glow_env.instance._shutting_down is True

    def test_no_statechanged_observer(self, glow_env):
        """FireGlowWindow no longer registers its own state observer."""
        calls = glow_env.nc.addObserver_selector_name_object_.call_args_list
        notif_names = [c[0][2] for c in calls]
        assert "com.note-taker.stateChanged" not in notif_names


# =====================================================================
# GlassPillPanel tests (AC: 1,2,3,4,5,7)
# =====================================================================


class TestGlassPillPanel:
    def test_init_returns_instance(self, pill_env):
        assert pill_env.instance is not None

    def test_show_creates_panel(self, pill_env):
        pill_env.instance.show()
        assert pill_env.instance._visible is True

    def test_show_builds_recording_ui(self, pill_env):
        pill_env.instance.show()
        assert pill_env.instance._dot_view is not None
        assert len(pill_env.instance._waveform_bars) == 7
        assert pill_env.instance._text_field is not None
        assert pill_env.instance._badge_field is not None

    def test_show_registers_audio_observer(self, pill_env):
        pill_env.instance.show()
        calls = pill_env.nc.addObserver_selector_name_object_.call_args_list
        notif_names = [c[0][2] for c in calls]
        assert "com.note-taker.audioLevel" in notif_names

    def test_hide_sets_invisible(self, pill_env):
        pill_env.instance.show()
        pill_env.instance.hide()
        assert pill_env.instance._visible is False

    def test_hide_unregisters_audio_observer(self, pill_env):
        pill_env.instance.show()
        pill_env.instance.hide()
        calls = pill_env.nc.removeObserver_name_object_.call_args_list
        notif_names = [c[0][1] for c in calls]
        assert "com.note-taker.audioLevel" in notif_names

    def test_panel_nonactivating(self, pill_env):
        """AC1: panel uses nonactivating mask (no focus steal)."""
        pill_env.instance.show()
        pill_env.panel.setIgnoresMouseEvents_.assert_called_with(True)

    def test_audio_level_updates_waveform(self, pill_env):
        """AC3: waveform bars respond to audio level."""
        pill_env.instance.show()
        notif = _make_audio_notification(0.8)
        pill_env.instance.handleAudioLevel_(notif)
        # Bars should have been updated (setFrame_ called)
        for bar in pill_env.instance._waveform_bars:
            bar.setFrame_.assert_called()

    def test_transcribing_state_hides_dot(self, pill_env):
        """AC5: dot hidden during transcribing."""
        pill_env.instance.show()
        pill_env.instance.update_state(AppState.TRANSCRIBING.value)
        pill_env.instance._dot_view.setHidden_.assert_called_with(True)

    def test_transcribing_state_updates_text(self, pill_env):
        """AC5: text changes to 'Transcribing...'."""
        pill_env.instance.show()
        pill_env.instance.update_state(AppState.TRANSCRIBING.value)
        pill_env.instance._text_field.setStringValue_.assert_called_with("Transcribing...")

    def test_transcribing_unregisters_audio(self, pill_env):
        """AC5: audio level observer removed during transcribing."""
        pill_env.instance.show()
        pill_env.instance.update_state(AppState.TRANSCRIBING.value)
        calls = pill_env.nc.removeObserver_name_object_.call_args_list
        notif_names = [c[0][1] for c in calls]
        assert "com.note-taker.audioLevel" in notif_names

    def test_reduce_motion_instant_show(self, pill_env):
        """AC7: instant show when reduce motion on."""
        pill_env.instance._reduce_motion = True
        pill_env.instance.show()
        pill_env.panel.setAlphaValue_.assert_called_with(1.0)

    def test_reduce_motion_no_dot_pulse(self, pill_env):
        """AC7: no dot pulse animation when reduce motion on."""
        pill_env.instance._reduce_motion = True
        pill_env.instance.show()
        dot = pill_env.instance._dot_view
        dot.layer().addAnimation_forKey_.assert_not_called()

    def test_hotkey_badge_reads_trigger_key(self, pill_env):
        """AC2: badge shows trigger key from defaults."""
        assert pill_env.instance._trigger_key == "option"

    def test_persistence_through_transcribing(self, pill_env):
        """AC4: pill stays visible through transcribing."""
        pill_env.instance.show()
        pill_env.instance.update_state(AppState.TRANSCRIBING.value)
        assert pill_env.instance._visible is True

    def test_shutdown_cleans_up(self, pill_env):
        pill_env.instance.show()
        pill_env.instance.shutdown()
        assert pill_env.instance._shutting_down is True

    def test_ignores_audio_when_shutting_down(self, pill_env):
        pill_env.instance.show()
        pill_env.instance._shutting_down = True
        notif = _make_audio_notification(0.5)
        pill_env.instance.handleAudioLevel_(notif)
        # Should not crash


# =====================================================================
# OverlayController tests (AC: 1,4,5,6)
# =====================================================================


class TestOverlayController:
    def test_init_creates_fire_glow_and_pill(self, ctrl_env):
        ctrl = ctrl_env.instance
        assert ctrl._fire_glow is not None
        assert ctrl._pill is not None

    def test_registers_state_observer(self, ctrl_env):
        calls = ctrl_env.nc.addObserver_selector_name_object_.call_args_list
        notif_names = [c[0][2] for c in calls]
        assert "com.note-taker.stateChanged" in notif_names

    def test_recording_shows_overlays(self, ctrl_env):
        """AC1: RECORDING triggers staggered show."""
        ctrl = ctrl_env.instance
        notif = _make_notification(AppState.IDLE.value, AppState.RECORDING.value)
        ctrl.handleStateChanged_(notif)
        assert ctrl._active is True

    def test_idle_hides_overlays(self, ctrl_env):
        """AC6: IDLE triggers staggered hide."""
        ctrl = ctrl_env.instance
        ctrl.handleStateChanged_(
            _make_notification(AppState.IDLE.value, AppState.RECORDING.value)
        )
        ctrl.handleStateChanged_(
            _make_notification(AppState.RECORDING.value, AppState.IDLE.value)
        )
        assert ctrl._active is False

    def test_transcribing_updates_pill(self, ctrl_env):
        """AC5: TRANSCRIBING updates pill state, stays active."""
        ctrl = ctrl_env.instance
        ctrl.handleStateChanged_(
            _make_notification(AppState.IDLE.value, AppState.RECORDING.value)
        )
        ctrl.handleStateChanged_(
            _make_notification(AppState.RECORDING.value, AppState.TRANSCRIBING.value)
        )
        assert ctrl._active is True

    def test_error_hides_overlays(self, ctrl_env):
        ctrl = ctrl_env.instance
        ctrl.handleStateChanged_(
            _make_notification(AppState.IDLE.value, AppState.RECORDING.value)
        )
        ctrl.handleStateChanged_(
            _make_notification(AppState.RECORDING.value, AppState.ERROR.value)
        )
        assert ctrl._active is False

    def test_ignores_when_shutting_down(self, ctrl_env):
        ctrl = ctrl_env.instance
        ctrl._shutting_down = True
        notif = _make_notification(AppState.IDLE.value, AppState.RECORDING.value)
        ctrl.handleStateChanged_(notif)
        assert ctrl._active is False

    def test_shutdown_cleans_all(self, ctrl_env):
        ctrl = ctrl_env.instance
        ctrl.shutdown()
        assert ctrl._shutting_down is True
        assert ctrl._fire_glow._shutting_down is True
        assert ctrl._pill._shutting_down is True

    def test_staggered_entrance_glow_before_pill(self, ctrl_env):
        """AC1/AC6: fire glow shows first, pill after glow completes."""
        ctrl = ctrl_env.instance
        call_order = []
        orig_glow_show = ctrl._fire_glow.show
        orig_pill_show = ctrl._pill.show

        def mock_glow_show(on_complete=None):
            call_order.append("glow_show")
            orig_glow_show(on_complete=on_complete)

        def mock_pill_show(on_complete=None):
            call_order.append("pill_show")
            orig_pill_show(on_complete=on_complete)

        ctrl._fire_glow.show = mock_glow_show
        ctrl._pill.show = mock_pill_show
        ctrl._fire_glow._reduce_motion = True
        ctrl._pill._reduce_motion = True

        ctrl.handleStateChanged_(
            _make_notification(AppState.IDLE.value, AppState.RECORDING.value)
        )
        assert call_order == ["glow_show", "pill_show"]

    def test_staggered_exit_pill_before_glow(self, ctrl_env):
        """AC6: pill hides first, fire glow hides after pill completes."""
        ctrl = ctrl_env.instance
        call_order = []
        orig_pill_hide = ctrl._pill.hide
        orig_glow_hide = ctrl._fire_glow.hide

        def mock_pill_hide(on_complete=None):
            call_order.append("pill_hide")
            orig_pill_hide(on_complete=on_complete)

        def mock_glow_hide(on_complete=None):
            call_order.append("glow_hide")
            orig_glow_hide(on_complete=on_complete)

        ctrl._pill.hide = mock_pill_hide
        ctrl._fire_glow.hide = mock_glow_hide
        ctrl._fire_glow._reduce_motion = True
        ctrl._pill._reduce_motion = True

        # Show first
        ctrl._fire_glow.show = ctrl._fire_glow.show  # keep original
        ctrl._pill.show = ctrl._pill.show
        ctrl.handleStateChanged_(
            _make_notification(AppState.IDLE.value, AppState.RECORDING.value)
        )
        call_order.clear()

        # Now hide
        ctrl.handleStateChanged_(
            _make_notification(AppState.RECORDING.value, AppState.IDLE.value)
        )
        assert call_order == ["pill_hide", "glow_hide"]

    def test_rapid_show_hide_show_does_not_tear_down_new_session(self, ctrl_env):
        """Fix #1/#2: stale callbacks don't tear down new show cycle."""
        ctrl = ctrl_env.instance
        ctrl._fire_glow._reduce_motion = True
        ctrl._pill._reduce_motion = True

        # Show
        ctrl.handleStateChanged_(
            _make_notification(AppState.IDLE.value, AppState.RECORDING.value)
        )
        assert ctrl._active is True

        # Hide
        ctrl.handleStateChanged_(
            _make_notification(AppState.RECORDING.value, AppState.IDLE.value)
        )
        assert ctrl._active is False

        # Show again immediately
        ctrl.handleStateChanged_(
            _make_notification(AppState.IDLE.value, AppState.RECORDING.value)
        )
        assert ctrl._active is True
        # The new session should still be active
