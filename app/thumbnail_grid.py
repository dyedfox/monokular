from PyQt6.QtCore import QEvent, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFontMetrics, QPixmap
from PyQt6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app import glyphs
from app.omarchy_theme import is_omarchy, scaled_font
from app.pdf_renderer import PdfRenderer

DEFAULT_THUMB_WIDTH = 180
MIN_COLUMNS = 4
SPACING = 10
CARD_PADDING = 16
TOP_BUTTON_SIZE = 40
TOP_BUTTON_MARGIN = 16
PREVIEW_BUTTON_HEIGHT = 22
# Card height beyond the scaled image: layout margins, spacing and the
# bottom row around the Preview button.
CARD_EXTRA_HEIGHT = 24

# On Omarchy the card's caption and button use the shell's bodySmall size,
# 11/12 of body text (11px at the default 12px).
_SMALL_TEXT_RATIO = 11 / 12

# A touchpad pinch reports many small fractional deltas over the course of
# one gesture; stepping the thumbnail size on every event would be too
# twitchy, so deltas accumulate until they cross this fraction.
PINCH_STEP_THRESHOLD = 0.08


class ThumbCard(QFrame):
    """A single selectable thumbnail card."""

    def __init__(self, index: int, pixmap: QPixmap, thumb_width: int, parent=None):
        super().__init__(parent)
        self.index = index
        self.selected = False
        self._view_pressed = False  # a view-mode click is in progress
        self._thumb_width = thumb_width
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._fit_to(pixmap)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(2)

        self._image = QLabel()
        self._image.setPixmap(pixmap)
        self._image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._image)

        self._label = QLabel(self.tr("Page {0}").format(index + 1))
        self._label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._label.setStyleSheet(
            "color: #555;" if is_omarchy() else "font-size: 11px; color: #555;"
        )

        bottom_row = QHBoxLayout()
        bottom_row.setContentsMargins(0, 0, 0, 0)
        bottom_row.addWidget(self._label, stretch=1)

        self._preview_btn = QPushButton(self.tr("Preview"))
        self._preview_btn.setToolTip(self.tr("Preview this page"))
        if not is_omarchy():
            self._preview_btn.setStyleSheet("font-size: 10px;")
        self._preview_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._preview_btn.clicked.connect(self._on_preview)
        bottom_row.addWidget(self._preview_btn)

        layout.addLayout(bottom_row)

        self._pixmap = pixmap
        self._apply_text_size()
        self._update_style()

    def _apply_text_size(self):
        """Caption and button sizes; on Omarchy they follow the app font,
        which changes live with `omarchy display text size`."""
        button_height = PREVIEW_BUTTON_HEIGHT
        if is_omarchy():
            small = scaled_font(self.font(), _SMALL_TEXT_RATIO)
            self._label.setFont(small)
            self._preview_btn.setFont(small)
            button_height = max(button_height, QFontMetrics(small).height() + 8)
        self._preview_btn.setFixedHeight(button_height)
        self._button_height = button_height
        self._fit_to(self._pixmap)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.FontChange and hasattr(self, "_preview_btn"):
            self._apply_text_size()

    def _fit_to(self, pixmap: QPixmap):
        card_width = self._thumb_width + CARD_PADDING
        button_height = getattr(self, "_button_height", PREVIEW_BUTTON_HEIGHT)
        card_height = (int(pixmap.height() * (self._thumb_width / pixmap.width()))
                       + CARD_EXTRA_HEIGHT + button_height)
        self.setFixedSize(card_width, card_height)

    def set_pixmap(self, pixmap: QPixmap):
        """Swap in a freshly rendered thumbnail, e.g. after the page was rotated."""
        self._image.setPixmap(pixmap)
        self._pixmap = pixmap
        self._fit_to(pixmap)

    def _owner(self) -> "ThumbnailGrid | None":
        """The grid this card sits in."""
        grid = self.parent()
        while grid and not isinstance(grid, ThumbnailGrid):
            grid = grid.parent()
        return grid

    def _on_preview(self):
        grid = self._owner()
        if grid:
            grid.preview_requested.emit(self.index)

    def mousePressEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self._on_preview()
            return

        grid = self._owner()
        if grid and grid.view_mode:
            # Opens on release, so sliding off the page cancels the click.
            self._view_pressed = event.button() == Qt.MouseButton.LeftButton
            return

        self.set_selected(not self.selected)
        if grid:
            grid.selection_changed.emit()

    def mouseReleaseEvent(self, event):
        if self._view_pressed and event.button() == Qt.MouseButton.LeftButton:
            self._view_pressed = False
            if self.rect().contains(event.position().toPoint()):
                self._on_preview()

    def set_selected(self, selected: bool):
        self.selected = selected
        self._update_style()

    def _update_style(self):
        if self.selected:
            self.setStyleSheet(
                "ThumbCard { border: 3px solid #2979ff; border-radius: 6px; background: #90caf9; }"
            )
        else:
            self.setStyleSheet(
                "ThumbCard { border: 1px solid #ccc; border-radius: 6px; background: white; }"
            )


class ThumbnailGrid(QScrollArea):
    """Scrollable grid of selectable page thumbnails. Adjusts columns to window width."""

    selection_changed = pyqtSignal()
    preview_requested = pyqtSignal(int)
    zoom_in_requested = pyqtSignal()
    zoom_out_requested = pyqtSignal()

    THUMB_SIZES = [100, 140, 180, 240, 320]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)

        self._container = QWidget()
        self._grid = QGridLayout(self._container)
        self._grid.setSpacing(SPACING)
        self._grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.setWidget(self._container)

        self._cards: list[ThumbCard] = []
        self._renderer: PdfRenderer | None = None
        self._thumb_width = DEFAULT_THUMB_WIDTH
        self._min_columns = MIN_COLUMNS
        self.view_mode = False  # a plain click previews a page instead of selecting it
        self._selected_set: set[int] = set()
        self._pinch_accum = 0.0

        # Two-finger pinch on a touchpad arrives as a native gesture targeted
        # at the viewport under the cursor, which QAbstractScrollArea doesn't
        # forward to this widget's own event handlers (unlike wheel events),
        # so it's caught with an event filter instead.
        self.viewport().installEventFilter(self)

        # Floating "back to top" button, overlaid on the viewport
        self._top_btn = QPushButton("\u25b2", self.viewport())
        self._top_btn.setToolTip(self.tr("Back to top  (Home)"))
        self._top_btn.setFixedSize(TOP_BUTTON_SIZE, TOP_BUTTON_SIZE)
        self._top_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._top_btn.setStyleSheet(
            "QPushButton {"
            f" border-radius: {TOP_BUTTON_SIZE // 2}px;"
            " background: rgba(41, 121, 255, 0.85); color: white;"
            " font-size: 15px; border: none; }"
            "QPushButton:hover { background: rgba(41, 121, 255, 1.0); }"
        )
        # White, like the arrow it replaces: the button keeps its own blue.
        glyphs.apply(self._top_btn, "go-top", color=QColor("white"))
        self._top_btn.clicked.connect(self.scroll_to_top)
        self._top_btn.hide()
        self.verticalScrollBar().valueChanged.connect(self._update_top_button)

    @property
    def min_columns(self) -> int:
        return self._min_columns

    @min_columns.setter
    def min_columns(self, value: int):
        if value != self._min_columns:
            self._min_columns = value
            if self._renderer:
                self._relayout(self._calc_columns())

    @property
    def thumb_width(self) -> int:
        return self._thumb_width

    @thumb_width.setter
    def thumb_width(self, value: int):
        if value != self._thumb_width:
            self._thumb_width = value
            if self._renderer:
                self._rebuild()

    def load(self, renderer: PdfRenderer):
        self._renderer = renderer
        self._selected_set.clear()
        self._rebuild()

    def _rebuild(self):
        """Re-render all cards at the current thumb width and re-lay them out."""
        old_selected = self._selected_set.copy()

        for card in self._cards:
            card.deleteLater()
        self._cards.clear()

        cols = self._calc_columns()

        for i in range(self._renderer.page_count):
            pixmap = self._renderer.render_page(i, self._thumb_width)
            card = ThumbCard(i, pixmap, self._thumb_width)
            if i in old_selected:
                card.set_selected(True)
            row, col = divmod(i, cols)
            self._grid.addWidget(card, row, col)
            self._cards.append(card)

        self._selected_set = old_selected

    def _calc_columns(self) -> int:
        available = self.viewport().width() - SPACING
        card_w = self._thumb_width + CARD_PADDING + SPACING
        cols = max(self._min_columns, available // card_w) if card_w > 0 else self._min_columns
        return cols

    def scroll_to_top(self):
        self.verticalScrollBar().setValue(0)

    def scroll_to_bottom(self):
        bar = self.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _update_top_button(self):
        """Show the button once the user has scrolled a meaningful distance.

        Half a viewport is the target, but a document that overflows by less
        than that would never reach the threshold, so cap it at half of
        whatever the document can actually scroll.
        """
        bar = self.verticalScrollBar()
        threshold = min(self.viewport().height() // 2, bar.maximum() // 2)
        self._top_btn.setVisible(bar.maximum() > 0 and bar.value() > threshold)

    def _position_top_button(self):
        x = self.viewport().width() - TOP_BUTTON_SIZE - TOP_BUTTON_MARGIN
        y = self.viewport().height() - TOP_BUTTON_SIZE - TOP_BUTTON_MARGIN
        self._top_btn.move(max(0, x), max(0, y))

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Home:
            self.scroll_to_top()
            event.accept()
        elif event.key() == Qt.Key.Key_End:
            self.scroll_to_bottom()
            event.accept()
        else:
            super().keyPressEvent(event)

    def wheelEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if event.angleDelta().y() > 0:
                self.zoom_in_requested.emit()
            else:
                self.zoom_out_requested.emit()
            event.accept()
        else:
            super().wheelEvent(event)

    def eventFilter(self, obj, event):
        if obj is self.viewport() and event.type() == QEvent.Type.NativeGesture:
            if event.gestureType() == Qt.NativeGestureType.ZoomNativeGesture:
                self._handle_pinch(event.value())
                return True
        return super().eventFilter(obj, event)

    def _handle_pinch(self, delta: float):
        self._pinch_accum += delta
        while self._pinch_accum >= PINCH_STEP_THRESHOLD:
            self.zoom_in_requested.emit()
            self._pinch_accum -= PINCH_STEP_THRESHOLD
        while self._pinch_accum <= -PINCH_STEP_THRESHOLD:
            self.zoom_out_requested.emit()
            self._pinch_accum += PINCH_STEP_THRESHOLD

    def refresh_card(self, index: int):
        """Re-render one thumbnail in place, keeping its selection."""
        if not self._renderer or not 0 <= index < len(self._cards):
            return
        self._cards[index].set_pixmap(self._renderer.render_page(index, self._thumb_width))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._position_top_button()
        self._update_top_button()
        if self._cards and self._renderer:
            new_cols = self._calc_columns()
            # Only re-layout if column count changed
            current_cols = 1
            if len(self._cards) > 1:
                pos0 = self._grid.indexOf(self._cards[0])
                pos1 = self._grid.indexOf(self._cards[1])
                if pos0 >= 0 and pos1 >= 0:
                    r0, c0, _, _ = self._grid.getItemPosition(pos0)
                    r1, c1, _, _ = self._grid.getItemPosition(pos1)
                    if r0 == r1:
                        current_cols = c1 - c0 + 1 if c1 > c0 else self._min_columns
            if new_cols != current_cols:
                self._relayout(new_cols)

    def _relayout(self, cols: int):
        """Move existing cards into new grid positions without re-rendering."""
        for card in self._cards:
            self._grid.removeWidget(card)
        for i, card in enumerate(self._cards):
            row, col = divmod(i, cols)
            self._grid.addWidget(card, row, col)

    def selected_indices(self) -> list[int]:
        self._selected_set = {c.index for c in self._cards if c.selected}
        return sorted(self._selected_set)

    def select_all(self):
        for card in self._cards:
            card.set_selected(True)
        self._selected_set = {c.index for c in self._cards}
        self.selection_changed.emit()

    def deselect_all(self):
        for card in self._cards:
            card.set_selected(False)
        self._selected_set.clear()
        self.selection_changed.emit()
