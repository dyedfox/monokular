import pytest
from PyQt6.QtCore import QCoreApplication
from PyQt6.QtGui import QAction, QKeySequence, QShortcut
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from app import i18n
from app.main_window import MainWindow
from app.pdf_renderer import PdfRenderer
from app.preview_dialog import PreviewDialog
from app.shortcuts_dialog import ShortcutsDialog

# "=" only stands in for "+" without Shift; it isn't listed on its own.
UNLISTED = {"=", "Ctrl+="}


@pytest.fixture
def window(qapp, clean_qsettings):
    w = MainWindow()
    yield w
    w.close()
    w.deleteLater()


@pytest.fixture
def preview(qapp, clean_qsettings, pdf_path):
    renderer = PdfRenderer(pdf_path)
    d = PreviewDialog(renderer, 0)
    yield d
    d.close()
    d.deleteLater()
    renderer.close()


def defined(widget):
    keys = {s.toString() for a in widget.findChildren(QAction) for s in a.shortcuts()}
    keys |= {s.key().toString() for s in widget.findChildren(QShortcut)}
    return keys - UNLISTED


def listed(rows):
    return {QKeySequence(k).toString() for keys, _ in rows for k in keys}


def test_every_main_window_shortcut_is_listed(window):
    # Home and End are handled by the thumbnail grid itself.
    assert listed(ShortcutsDialog(window).main_rows) == defined(window) | {"Home", "End"}


def test_every_preview_shortcut_is_listed(preview):
    assert listed(ShortcutsDialog(preview).preview_rows) == defined(preview)


@pytest.fixture
def opened(monkeypatch):
    seen = []
    monkeypatch.setattr(ShortcutsDialog, "exec", lambda self: seen.append(self))
    return seen


def test_the_toolbar_button_opens_the_list(window, opened):
    window._shortcuts_action.trigger()
    assert len(opened) == 1


@pytest.mark.parametrize("which", ["window", "preview"])
def test_f1_opens_the_list(request, opened, which):
    widget = request.getfixturevalue(which)
    widget.show()
    widget.activateWindow()
    QApplication.processEvents()
    QTest.keySequence(widget.focusWidget() or widget, "F1")
    assert len(opened) == 1


@pytest.mark.parametrize("lang", i18n.LANGUAGES)
def test_descriptions_are_translated_and_free_of_keys(qapp, lang):
    from PyQt6.QtCore import QTranslator

    english = ShortcutsDialog()
    translator = QTranslator()
    assert translator.load(f"monokular_{lang}", i18n.translations_dir())
    QCoreApplication.installTranslator(translator)
    try:
        dialog = ShortcutsDialog()
    finally:
        QCoreApplication.removeTranslator(translator)
    for before, after in ((english.main_rows, dialog.main_rows),
                          (english.preview_rows, dialog.preview_rows)):
        for (_, source), (_, text) in zip(before, after):
            assert text and "(" not in text
            assert text != source or source == "Zoom"
