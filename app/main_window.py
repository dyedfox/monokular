import os

from PyQt6.QtCore import QCoreApplication, QEvent, QSettings, QSize, Qt, QTimer
from PyQt6.QtGui import QActionGroup, QIcon, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QFileDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QSizePolicy,
    QStackedWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from app import glyphs, pdf_info
from app.export_dialog import ExportDialog
from app.info_dialog import InfoDialog
from app.omarchy_theme import is_omarchy, scaled_font
from app.pdf_renderer import PdfRenderer
from app.preview_dialog import PreviewDialog
from app.settings import Settings
from app.settings_dialog import SettingsDialog
from app.shortcuts_dialog import SHORTCUTS_KEY, ShortcutsDialog
from app.thumbnail_grid import ThumbnailGrid
from app.version import PROJECT_URL, __version__


def _set_shortcut(action, *keys: str):
    """Give an action its shortcuts and name the first one in its tooltip."""
    action.setShortcuts([QKeySequence(key) for key in keys])
    native = action.shortcut().toString(QKeySequence.SequenceFormat.NativeText)
    action.setToolTip(f"{action.toolTip()}  ({native})")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Monokular")
        self.setMinimumSize(1000, 700)
        self.setAcceptDrops(True)

        self._renderer: PdfRenderer | None = None
        self._settings = Settings()

        # Toolbar
        toolbar = QToolBar("Main")
        toolbar.setMovable(False)
        self.addToolBar(toolbar)

        open_action = toolbar.addAction(self.tr("Open PDF"))
        open_action.triggered.connect(self._open_file)

        self._info_action = toolbar.addAction(self.tr("Info"))
        self._info_action.setShortcut(QKeySequence("Ctrl+I"))
        self._info_action.triggered.connect(self._show_info)
        self._info_action.setEnabled(False)
        if not glyphs.apply(self._info_action, "document-properties"):
            theme_icon = QIcon.fromTheme("document-properties")
            if not theme_icon.isNull():
                self._info_action.setIcon(theme_icon)
        self._update_info_tooltip()

        toolbar.addSeparator()

        # What a plain click on a thumbnail does
        self._select_mode_action = toolbar.addAction(self.tr("Select"))
        self._select_mode_action.setToolTip(self.tr("Click a page to select it"))
        self._view_mode_action = toolbar.addAction(self.tr("View"))
        self._view_mode_action.setToolTip(self.tr("Click a page to preview it"))
        mode_group = QActionGroup(self)  # exclusive: one of the two is always on
        for action in (self._select_mode_action, self._view_mode_action):
            action.setCheckable(True)
            mode_group.addAction(action)

        toolbar.addSeparator()

        self._select_all_action = toolbar.addAction(self.tr("Select All"))
        self._select_all_action.triggered.connect(self._select_all)
        self._select_all_action.setEnabled(False)

        self._deselect_action = toolbar.addAction(self.tr("Deselect All"))
        self._deselect_action.triggered.connect(self._deselect_all)
        self._deselect_action.setEnabled(False)

        toolbar.addSeparator()

        self._rotate_left_action = toolbar.addAction("\u21ba")
        self._rotate_left_action.setToolTip(self.tr("Rotate selected pages left"))
        self._rotate_left_action.triggered.connect(lambda: self._rotate_selected(-90))
        self._rotate_left_action.setEnabled(False)

        self._rotate_right_action = toolbar.addAction("\u21bb")
        self._rotate_right_action.setToolTip(self.tr("Rotate selected pages right"))
        self._rotate_right_action.triggered.connect(lambda: self._rotate_selected(90))
        self._rotate_right_action.setEnabled(False)

        toolbar.addSeparator()

        self._export_action = toolbar.addAction(self.tr("Export Selected"))
        self._export_action.triggered.connect(self._export)
        self._export_action.setEnabled(False)

        toolbar.addSeparator()

        self._zoom_out_action = toolbar.addAction("🔍−")
        self._zoom_out_action.setToolTip(self.tr("Smaller thumbnails"))
        self._zoom_out_action.triggered.connect(self._thumb_zoom_out)

        self._zoom_label = QLabel(f" {ThumbnailGrid.THUMB_SIZES.index(180) + 1}/{len(ThumbnailGrid.THUMB_SIZES)} ")
        toolbar.addWidget(self._zoom_label)

        self._zoom_in_action = toolbar.addAction("🔍+")
        self._zoom_in_action.setToolTip(self.tr("Larger thumbnails"))
        self._zoom_in_action.triggered.connect(self._thumb_zoom_in)

        # Apply saved thumbnail size
        saved_size = self._settings.get("thumbnails/default_size")
        if saved_size in ThumbnailGrid.THUMB_SIZES:
            self._thumb_size_idx = ThumbnailGrid.THUMB_SIZES.index(saved_size)
        else:
            self._thumb_size_idx = ThumbnailGrid.THUMB_SIZES.index(180)
        self._grid = ThumbnailGrid()
        self._grid.thumb_width = ThumbnailGrid.THUMB_SIZES[self._thumb_size_idx]
        self._grid.min_columns = self._settings.get("thumbnails/min_columns")
        self._update_zoom_label()

        for action, name in (
            (self._select_mode_action, "mode-select"),
            (self._view_mode_action, "mode-view"),
            (self._rotate_left_action, "rotate-left"),
            (self._rotate_right_action, "rotate-right"),
            (self._zoom_out_action, "zoom-out"),
            (self._zoom_in_action, "zoom-in"),
        ):
            if glyphs.apply(action, name):
                toolbar.setIconSize(QSize(20, 20))

        for action, *keys in (
            (open_action, "Ctrl+O"),
            (self._export_action, "Ctrl+E"),
            (self._select_all_action, "Ctrl+A"),
            (self._deselect_action, "Ctrl+Shift+A"),
            (self._select_mode_action, "S"),
            (self._view_mode_action, "V"),
            (self._zoom_in_action, "Ctrl++", "Ctrl+="),  # "=": "+" without Shift
            (self._zoom_out_action, "Ctrl+-"),
        ):
            _set_shortcut(action, *keys)

        toolbar.addSeparator()

        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        toolbar.addWidget(spacer)

        settings_action = toolbar.addAction(self.tr("Settings"))
        settings_action.triggered.connect(self._open_settings)

        self._shortcuts_action = toolbar.addAction(
            QCoreApplication.translate("ShortcutsDialog", "Keyboard Shortcuts"))
        self._shortcuts_action.triggered.connect(self._show_shortcuts)
        _set_shortcut(self._shortcuts_action, SHORTCUTS_KEY)
        # Shown on the button; the toolbar's overflow menu keeps the full name.
        self._shortcuts_action.setIconText("\u2328")

        about_action = toolbar.addAction(self.tr("About"))
        about_action.triggered.connect(self._show_about)

        for action, name in (
            (settings_action, "settings"),
            (self._shortcuts_action, "shortcuts"),
            (about_action, "about"),
        ):
            glyphs.apply(action, name)

        # Central: stack with placeholder and grid
        self._stack = QStackedWidget()

        self._placeholder = QLabel(self.tr("Open a PDF or drag & drop one here"))
        self._placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if is_omarchy():
            # 1.5x body text, following the shell's text size (see changeEvent).
            self._placeholder.setStyleSheet("color: #888;")
            self._apply_placeholder_font()
        else:
            self._placeholder.setStyleSheet("font-size: 18px; color: #888;")

        self._stack.addWidget(self._placeholder)
        self._stack.addWidget(self._grid)
        self._stack.setCurrentWidget(self._placeholder)

        self.setCentralWidget(self._stack)

        # Status bar for selection info
        self._status_label = QLabel(self.tr("No pages selected"))
        self.statusBar().addWidget(self._status_label)
        self._click_hint = QLabel()
        self.statusBar().addPermanentWidget(self._click_hint)
        self._grid.selection_changed.connect(self._update_selection_status)
        self._grid.preview_requested.connect(self._preview_page)
        self._grid.zoom_in_requested.connect(self._thumb_zoom_in)
        self._grid.zoom_out_requested.connect(self._thumb_zoom_out)

        view_mode = self._settings.get("general/click_mode") == "view"
        (self._view_mode_action if view_mode else self._select_mode_action).setChecked(True)
        self._apply_click_mode()
        mode_group.triggered.connect(self._on_click_mode_chosen)

        # Keyboard shortcuts
        QShortcut(QKeySequence("Ctrl+Q"), self, self.close)

        # Restore saved geometry
        settings = QSettings("Monokular", "Monokular")
        geometry = settings.value("window/geometry")
        if geometry:
            self.restoreGeometry(geometry)

    def _apply_placeholder_font(self):
        self._placeholder.setFont(scaled_font(self.font(), 1.5))

    def changeEvent(self, event):
        super().changeEvent(event)
        # A live `omarchy display text size` change reaches the window as a
        # new app font; the placeholder's own font is derived from it.
        if (event.type() == QEvent.Type.FontChange and is_omarchy()
                and hasattr(self, "_placeholder")):
            self._apply_placeholder_font()

    def closeEvent(self, event):
        settings = QSettings("Monokular", "Monokular")
        settings.setValue("window/geometry", self.saveGeometry())
        super().closeEvent(event)

    def _open_file(self):
        start_dir = ""
        if self._settings.get("general/remember_last_dir"):
            start_dir = self._settings.get("general/last_open_dir")
        path, _ = QFileDialog.getOpenFileName(
            self, self.tr("Open PDF"), start_dir, self.tr("PDF Files (*.pdf)")
        )
        if not path:
            return
        self._load_pdf(path)

    def _load_pdf(self, path: str):
        if self._renderer:
            self._renderer.close()

        self._renderer = PdfRenderer(path)
        self.setWindowTitle(f"Monokular — {path.split('/')[-1]}")

        if self._settings.get("general/remember_last_dir"):
            self._settings.set("general/last_open_dir", os.path.dirname(path))

        self._grid.load(self._renderer)
        self._stack.setCurrentWidget(self._grid)

        self._info_action.setEnabled(True)
        self._update_info_tooltip()
        self._select_all_action.setEnabled(True)
        self._deselect_action.setEnabled(True)
        self._export_action.setEnabled(True)
        self._update_selection_status()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.toLocalFile().lower().endswith(".pdf"):
                    event.acceptProposedAction()
                    return

    def dropEvent(self, event):
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if path.lower().endswith(".pdf"):
                event.acceptProposedAction()
                # Rendering every thumbnail takes a second or more; doing it
                # here would hold the drag-and-drop session (and the drag
                # source) open until it finished.
                QTimer.singleShot(0, lambda: self._load_pdf(path))
                return

    def _on_click_mode_chosen(self):
        self._apply_click_mode()
        self._settings.set("general/click_mode", "view" if self._grid.view_mode else "select")

    def _apply_click_mode(self):
        self._grid.view_mode = self._view_mode_action.isChecked()
        self._click_hint.setText(
            self.tr("Click a page to preview it") if self._grid.view_mode
            else self.tr("Ctrl+Click to preview")
        )

    def _select_all(self):
        self._grid.select_all()

    def _deselect_all(self):
        self._grid.deselect_all()

    def _rotate_selected(self, delta: int):
        """Turn every selected page and refresh just those thumbnails."""
        if not self._renderer:
            return
        for idx in self._grid.selected_indices():
            self._renderer.rotate(idx, delta)
            self._grid.refresh_card(idx)

    def _update_selection_status(self):
        selected = self._grid.selected_indices()
        self._rotate_left_action.setEnabled(bool(selected))
        self._rotate_right_action.setEnabled(bool(selected))
        if not selected:
            self._status_label.setText(self.tr("No pages selected"))
        else:
            pages = ", ".join(str(i + 1) for i in selected)
            self._status_label.setText(
                self.tr("Selected (%n): pages {0}", "", len(selected)).format(pages)
            )

    def _export(self):
        selected = self._grid.selected_indices()
        if not selected:
            QMessageBox.information(self, self.tr("Export"), self.tr("No pages selected."))
            return
        dialog = ExportDialog(self._renderer, selected, self._settings, self)
        dialog.exec()

    def _preview_page(self, index: int):
        if self._renderer:
            selected = set(self._grid.selected_indices())
            dialog = PreviewDialog(
                self._renderer, index, selected, self,
                wheel_action=self._settings.get("preview/wheel_action"),
            )
            dialog.selection_toggled.connect(self._on_preview_selection_toggled)
            dialog.rotation_changed.connect(self._on_preview_rotation_changed)
            dialog.exec()

    def _on_preview_selection_toggled(self, page_index: int, selected: bool):
        """Sync selection change from preview dialog back to the thumbnail grid."""
        if 0 <= page_index < len(self._grid._cards):
            self._grid._cards[page_index].set_selected(selected)
            self._grid.selection_changed.emit()

    def _on_preview_rotation_changed(self, page_index: int):
        """Mirror a rotation made in the preview back onto its thumbnail."""
        self._grid.refresh_card(page_index)

    def _thumb_zoom_in(self):
        sizes = ThumbnailGrid.THUMB_SIZES
        if self._thumb_size_idx < len(sizes) - 1:
            self._thumb_size_idx += 1
            self._grid.thumb_width = sizes[self._thumb_size_idx]
            self._update_zoom_label()

    def _thumb_zoom_out(self):
        sizes = ThumbnailGrid.THUMB_SIZES
        if self._thumb_size_idx > 0:
            self._thumb_size_idx -= 1
            self._grid.thumb_width = sizes[self._thumb_size_idx]
            self._update_zoom_label()

    def _update_zoom_label(self):
        sizes = ThumbnailGrid.THUMB_SIZES
        self._zoom_label.setText(f" {self._thumb_size_idx + 1}/{len(sizes)} ")

    def _open_settings(self):
        dialog = SettingsDialog(self._settings, self)
        if dialog.exec():
            # Apply changed settings
            new_size = self._settings.get("thumbnails/default_size")
            if new_size in ThumbnailGrid.THUMB_SIZES:
                self._thumb_size_idx = ThumbnailGrid.THUMB_SIZES.index(new_size)
                self._grid.thumb_width = new_size
                self._update_zoom_label()
            self._grid.min_columns = self._settings.get("thumbnails/min_columns")

    def _update_info_tooltip(self):
        tip = self.tr("Document info  (Ctrl+I)")
        if self._renderer:
            # The file name first: hovering is the quick way to see it.
            tip = f"{os.path.basename(self._renderer.path)}\n{tip}"
        self._info_action.setToolTip(tip)

    def _show_info(self):
        if self._renderer:
            InfoDialog(pdf_info.collect(self._renderer), self).exec()

    def _show_shortcuts(self):
        ShortcutsDialog(self).exec()

    def _show_about(self):
        QMessageBox.about(
            self,
            self.tr("About Monokular"),
            f"<h3>Monokular v{__version__}</h3>"
            f"<p>{self.tr('Export PDF pages as images — one thing, done well.')}</p>"
            f"<p>{self.tr('License: {0}').format('GPL-3.0-or-later')}</p>"
            f'<p><a href="{PROJECT_URL}">{PROJECT_URL.removeprefix("https://")}</a></p>',
        )
