import pytest
from PyQt6.QtCore import QCoreApplication
from PyQt6.QtGui import QIcon

from app import omarchy_theme


@pytest.fixture
def on_omarchy(monkeypatch):
    monkeypatch.setenv("OMARCHY_PATH", "/usr/share/omarchy")


def test_omarchys_gtk3_theme_is_swapped_for_the_portal(on_omarchy, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORMTHEME", "gtk3")
    omarchy_theme.prefer_portal_dialogs()
    assert omarchy_theme.os.environ["QT_QPA_PLATFORMTHEME"] == "xdgdesktopportal"


def test_an_unset_theme_on_omarchy_also_gets_the_portal(on_omarchy, monkeypatch):
    monkeypatch.delenv("QT_QPA_PLATFORMTHEME", raising=False)
    omarchy_theme.prefer_portal_dialogs()
    assert omarchy_theme.os.environ["QT_QPA_PLATFORMTHEME"] == "xdgdesktopportal"


def test_a_theme_the_user_chose_is_left_alone(on_omarchy, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORMTHEME", "qt6ct")
    omarchy_theme.prefer_portal_dialogs()
    assert omarchy_theme.os.environ["QT_QPA_PLATFORMTHEME"] == "qt6ct"


def test_outside_omarchy_the_theme_is_never_touched(monkeypatch):
    monkeypatch.delenv("OMARCHY_PATH", raising=False)
    monkeypatch.setenv("QT_QPA_PLATFORMTHEME", "gtk3")
    omarchy_theme.prefer_portal_dialogs()
    assert omarchy_theme.os.environ["QT_QPA_PLATFORMTHEME"] == "gtk3"


class _FakeDesktop:
    def __init__(self, app):
        self._app = app

    _apply = omarchy_theme._DesktopInterface._apply


def test_the_desktop_icon_theme_becomes_the_app_icon_theme(qapp):
    original = QIcon.themeName()
    try:
        _FakeDesktop(qapp)._apply("icon-theme", "Yaru-blue")
        assert QIcon.themeName() == "Yaru-blue"
    finally:
        QIcon.setThemeName(original)


@pytest.fixture
def button_labels(qapp):
    labels = omarchy_theme._ButtonLabels(qapp)
    qapp.installTranslator(labels)
    yield
    qapp.removeTranslator(labels)


def test_ok_and_cancel_get_gtk_style_mnemonics(button_labels):
    assert QCoreApplication.translate("QPlatformTheme", "OK") == "&OK"
    assert QCoreApplication.translate("QPlatformTheme", "Cancel") == "&Cancel"


def test_every_other_text_is_left_to_the_normal_catalogues(qapp):
    # An empty answer here would count as a translation and blank the UI.
    # Asked directly rather than through the app: Omarchy's qtengine platform
    # theme loads Qt's own catalogue for the system locale, which translates
    # "Close" by itself.
    labels = omarchy_theme._ButtonLabels(qapp)
    assert labels.translate("MainWindow", "Open PDF") is None
    assert labels.translate("QPlatformTheme", "Close") is None


def test_scrollbars_follow_the_theme_palette(qapp):
    palette = omarchy_theme._build_palette({"foreground": "#102030", "accent": "#405060"})
    qss = omarchy_theme._scrollbar_qss(palette)
    assert "rgba(16, 32, 48, 0.28)" in qss  # idle handle: translucent text color
    assert "rgba(64, 80, 96, 0.85)" in qss  # pressed handle: accent
    assert "add-line, QScrollBar::sub-line { width: 0; height: 0;" in qss  # no arrows


def test_outside_omarchy_no_stylesheet_is_set(qapp, monkeypatch):
    monkeypatch.delenv("OMARCHY_PATH", raising=False)
    before = qapp.styleSheet()
    assert omarchy_theme.apply(qapp) is None
    assert qapp.styleSheet() == before
