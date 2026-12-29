import pytest

from app.main_window import MainWindow


@pytest.fixture
def window(qapp, clean_qsettings, pdf_path):
    w = MainWindow()
    w._load_pdf(pdf_path)
    yield w
    w.deleteLater()


def select(window, *indices):
    for i in indices:
        window._grid._cards[i].set_selected(True)
    window._grid.selection_changed.emit()


def test_rotate_actions_start_disabled(window):
    assert window._rotate_left_action.isEnabled() is False
    assert window._rotate_right_action.isEnabled() is False


def test_rotate_actions_enable_once_pages_are_selected(window):
    select(window, 0)
    assert window._rotate_left_action.isEnabled() is True
    assert window._rotate_right_action.isEnabled() is True


def test_rotate_actions_disable_again_when_the_selection_is_cleared(window):
    select(window, 0)
    window._deselect_all()
    assert window._rotate_right_action.isEnabled() is False


def test_rotating_turns_every_selected_page(window):
    select(window, 0, 2)
    window._rotate_selected(90)

    assert window._renderer.rotation(0) == 90
    assert window._renderer.rotation(2) == 90


def test_rotating_leaves_unselected_pages_upright(window):
    select(window, 0)
    window._rotate_selected(90)
    assert window._renderer.rotation(1) == 0


def test_rotating_updates_the_thumbnail(window):
    select(window, 0)
    tall = window._grid._cards[0].height()
    window._rotate_selected(90)
    assert window._grid._cards[0].height() < tall


def test_rotation_in_the_preview_reaches_the_grid(window):
    tall = window._grid._cards[1].height()
    window._renderer.rotate(1, 90)
    window._on_preview_rotation_changed(1)
    assert window._grid._cards[1].height() < tall


def test_opening_another_pdf_starts_from_unrotated_pages(window, pdf_path):
    select(window, 0)
    window._rotate_selected(180)
    window._load_pdf(pdf_path)
    assert window._renderer.rotation(0) == 0


def drop_event(path):
    from PyQt6.QtCore import QMimeData, QPointF, Qt, QUrl
    from PyQt6.QtGui import QDropEvent

    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(path)])
    event = QDropEvent(
        QPointF(10, 10), Qt.DropAction.CopyAction, mime,
        Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
    )
    return event, mime


def test_a_dropped_pdf_is_accepted_and_loaded_after_the_drop_returns(qapp, clean_qsettings, pdf_path):
    w = MainWindow()
    event, _mime = drop_event(pdf_path)
    w.dropEvent(event)

    # The drop handler itself must return quickly, before any rendering.
    assert event.isAccepted()
    assert w._renderer is None

    from PyQt6.QtTest import QTest
    QTest.qWait(50)
    assert w._renderer is not None and w._renderer.path == pdf_path
    w.deleteLater()


def test_about_links_to_the_project_repository(window, monkeypatch):
    from PyQt6.QtWidgets import QMessageBox

    shown = []
    monkeypatch.setattr(QMessageBox, "about", lambda parent, title, text: shown.append(text))
    window._show_about()

    assert '<a href="https://github.com/dyedfox/monokular">' in shown[0]


def test_info_is_unavailable_until_a_pdf_is_open(qapp, clean_qsettings):
    w = MainWindow()
    assert w._info_action.isEnabled() is False
    w.deleteLater()


def test_info_tooltip_names_the_open_file(window, pdf_path):
    import os

    assert window._info_action.isEnabled() is True
    assert window._info_action.toolTip().startswith(os.path.basename(pdf_path))


def test_info_opens_with_the_open_documents_facts(window, monkeypatch):
    from app import info_dialog

    shown = []
    monkeypatch.setattr(info_dialog.InfoDialog, "exec", lambda self: shown.append(self._info))
    window._info_action.trigger()

    assert shown[0].path == window._renderer.path
    assert shown[0].page_count == window._renderer.page_count


@pytest.fixture
def previewed(window, monkeypatch):
    """Page indices whose preview was opened, without showing the dialog."""
    from app.preview_dialog import PreviewDialog

    opened = []
    monkeypatch.setattr(PreviewDialog, "exec", lambda self: opened.append(self._page_index))
    return opened


def click(window, index, **kwargs):
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest

    QTest.mouseClick(window._grid._cards[index], kwargs.pop("button", Qt.MouseButton.LeftButton),
                     **kwargs)


def test_the_app_starts_in_select_mode(window, previewed):
    assert window._select_mode_action.isChecked()
    click(window, 1)
    assert window._grid.selected_indices() == [1]
    assert previewed == []


def test_in_view_mode_a_click_previews_and_does_not_select(window, previewed):
    window._view_mode_action.trigger()
    click(window, 1)
    assert previewed == [1]
    assert window._grid.selected_indices() == []


@pytest.mark.parametrize("mode", ["_select_mode_action", "_view_mode_action"])
def test_ctrl_click_previews_once_in_either_mode(window, previewed, mode):
    from PyQt6.QtCore import Qt

    getattr(window, mode).trigger()
    click(window, 2, modifier=Qt.KeyboardModifier.ControlModifier)
    assert previewed == [2]
    assert window._grid.selected_indices() == []


def test_in_view_mode_only_a_finished_left_click_previews(window, previewed):
    from PyQt6.QtCore import QPoint, Qt
    from PyQt6.QtTest import QTest

    window._view_mode_action.trigger()
    click(window, 0, button=Qt.MouseButton.RightButton)
    card = window._grid._cards[0]
    QTest.mousePress(card, Qt.MouseButton.LeftButton)
    QTest.mouseRelease(card, Qt.MouseButton.LeftButton, pos=QPoint(-20, -20))
    assert previewed == []


def test_switching_modes_keeps_the_selection(window, previewed):
    select(window, 0, 2)
    window._view_mode_action.trigger()
    click(window, 1)
    window._select_mode_action.trigger()
    assert window._grid.selected_indices() == [0, 2]


def test_view_mode_survives_resizing_thumbnails(window, previewed):
    window._view_mode_action.trigger()
    window._thumb_zoom_in()
    click(window, 0)
    assert previewed == [0]


def test_the_click_mode_is_remembered(window):
    window._view_mode_action.trigger()
    again = MainWindow()
    assert again._view_mode_action.isChecked()
    assert again._grid.view_mode is True
    assert again._click_hint.text() == window._click_hint.text() != ""
    again.deleteLater()


def keys(window, sequence):
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication

    window.show()
    window.activateWindow()
    QApplication.processEvents()
    QTest.keySequence(window, sequence)


def test_ctrl_a_selects_all_and_ctrl_shift_a_deselects(window):
    keys(window, "Ctrl+A")
    assert window._grid.selected_indices() == [0, 1, 2]
    keys(window, "Ctrl+Shift+A")
    assert window._grid.selected_indices() == []


def test_v_and_s_switch_the_click_mode(window):
    keys(window, "V")
    assert window._grid.view_mode is True
    keys(window, "V")  # pressing it again stays in view mode
    assert window._grid.view_mode is True
    keys(window, "S")
    assert window._grid.view_mode is False


@pytest.mark.parametrize("key, step", [("Ctrl++", 1), ("Ctrl+=", 1), ("Ctrl+-", -1)])
def test_ctrl_plus_and_minus_resize_thumbnails(window, key, step):
    before = window._thumb_size_idx
    keys(window, key)
    assert window._thumb_size_idx == before + step


def test_ctrl_e_exports_the_selection(window, monkeypatch):
    from app.export_dialog import ExportDialog

    opened = []
    monkeypatch.setattr(ExportDialog, "exec", lambda self: opened.append(1))
    select(window, 0)
    keys(window, "Ctrl+E")
    assert opened == [1]


def test_ctrl_o_asks_for_a_file(window, monkeypatch):
    from PyQt6.QtWidgets import QFileDialog

    asked = []
    monkeypatch.setattr(QFileDialog, "getOpenFileName",
                        lambda *args: asked.append(1) or ("", ""))
    keys(window, "Ctrl+O")
    assert asked == [1]


def test_no_two_shortcuts_in_the_main_window_clash(window):
    from PyQt6.QtGui import QAction, QShortcut

    found = [s.toString() for a in window.findChildren(QAction) for s in a.shortcuts()]
    found += [s.key().toString() for s in window.findChildren(QShortcut)]
    assert "Ctrl+Q" in found and "Ctrl+I" in found
    assert len(found) == len(set(found))


def test_tooltips_name_the_shortcut(window):
    assert window._zoom_in_action.toolTip().endswith("(Ctrl++)")
    assert window._export_action.toolTip().endswith("(Ctrl+E)")
