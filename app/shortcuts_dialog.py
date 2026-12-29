from PyQt6.QtCore import QCoreApplication, Qt
from PyQt6.QtGui import QFont, QKeySequence
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QVBoxLayout,
)

SHORTCUTS_KEY = "F1"

_ARROWS = {"Left": "←", "Right": "→"}


def _key_text(key: str) -> str:
    native = QKeySequence(key).toString(QKeySequence.SequenceFormat.NativeText)
    # Coding fonts draw "++" as one glyph; a zero-width non-joiner parts them.
    return _ARROWS.get(key, native.replace("++", "+\u200c+"))


def _without_key(text: str) -> str:
    """Drop the key some tooltips end with, as in "Rotate left  ([)"."""
    return text.split("  (")[0]


class ShortcutsDialog(QDialog):
    """Read-only list of every keyboard shortcut, by window.

    Descriptions reuse the texts of the buttons they stand for, hence the
    translate() calls with other classes' contexts.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(self.tr("Keyboard Shortcuts"))
        translate = QCoreApplication.translate

        self.main_rows = [
            (["Ctrl+O"], translate("MainWindow", "Open PDF")),
            (["Ctrl+I"], translate("InfoDialog", "Document Info")),
            (["S"], translate("MainWindow", "Click a page to select it")),
            (["V"], translate("MainWindow", "Click a page to preview it")),
            (["Ctrl+A"], translate("MainWindow", "Select All")),
            (["Ctrl+Shift+A"], translate("MainWindow", "Deselect All")),
            (["Ctrl+E"], translate("MainWindow", "Export Selected")),
            (["Ctrl++"], translate("MainWindow", "Larger thumbnails")),
            (["Ctrl+-"], translate("MainWindow", "Smaller thumbnails")),
            (["Home"], _without_key(translate("ThumbnailGrid", "Back to top  (Home)"))),
            (["End"], self.tr("Go to the bottom")),
            ([SHORTCUTS_KEY], self.tr("Keyboard Shortcuts")),
            (["Ctrl+Q"], self.tr("Quit")),
        ]
        self.preview_rows = [
            (["Left"], translate("PreviewDialog", "Previous page")),
            (["Right"], translate("PreviewDialog", "Next page")),
            (["Home"], self.tr("First page")),
            (["End"], self.tr("Last page")),
            (["+", "-"], translate("SettingsDialog", "Zoom")),
            (["Ctrl+0"], translate("PreviewDialog", "Reset")),
            (["F"], translate("PreviewDialog", "Fit to window")),
            (["["], _without_key(translate("PreviewDialog", "Rotate left  ([)"))),
            (["]"], _without_key(translate("PreviewDialog", "Rotate right  (])"))),
            (["S"], translate("PreviewDialog", "Select for export")),
            ([SHORTCUTS_KEY], self.tr("Keyboard Shortcuts")),
        ]

        layout = QVBoxLayout(self)
        columns = QHBoxLayout()
        columns.setSpacing(32)
        columns.addLayout(self._column(
            self.tr("Main window"), self.main_rows,
            translate("MainWindow", "Ctrl+Click to preview")))
        columns.addLayout(self._column(
            translate("ThumbCard", "Preview"), self.preview_rows,
            translate("SettingsDialog", "Ctrl+wheel always zooms.")))
        layout.addLayout(columns)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)

    def _column(self, title: str, rows, mouse_note: str) -> QVBoxLayout:
        bold = QFont(self.font())
        bold.setBold(True)

        form = QFormLayout()
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(8)  # otherwise inherited from the columns' gap
        heading = QLabel(title)
        heading.setFont(bold)
        form.addRow(heading)
        for keys, description in rows:
            key_label = QLabel(" / ".join(_key_text(key) for key in keys))
            key_label.setFont(bold)
            # Key names stay left-to-right in right-to-left languages.
            key_label.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
            form.addRow(key_label, QLabel(description))

        column = QVBoxLayout()
        column.addLayout(form)
        column.addSpacing(8)
        column.addWidget(QLabel(mouse_note))
        column.addStretch()
        return column
