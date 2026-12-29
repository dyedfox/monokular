from PyQt6.QtCore import QEvent, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QIntValidator, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
)

from app import glyphs
from app.pdf_renderer import PdfRenderer
from app.settings import restore_geometry, save_geometry
from app.shortcuts_dialog import SHORTCUTS_KEY, ShortcutsDialog

ZOOM_LEVELS = [0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0, 4.0]
BASE_WIDTH = 900

# A touchpad pinch reports many small fractional deltas over the course of
# one gesture; stepping ZOOM_LEVELS on every event would be too twitchy, so
# deltas accumulate until they cross this fraction.
PINCH_STEP_THRESHOLD = 0.08

# One notch of a standard mouse wheel; touchpads report fractions of it, which
# accumulate until they add up to a whole step.
WHEEL_STEP = 120

# "=" is "+" without Shift on most layouts.
ZOOM_IN_KEYS = ["+", "="]
ZOOM_OUT_KEYS = ["-"]
ROTATE_LEFT_KEY = "["
ROTATE_RIGHT_KEY = "]"
FIT_KEY = "F"
SELECT_KEY = "S"
RESET_KEY = "Ctrl+0"

# Shortcuts the page field must not claim as typed text; none of them is ever
# part of a page number.
# Key codes rather than text: on a Cyrillic layout, say, the F key types
# another letter but Qt still reports (and matches shortcuts by) Key_F.
PAGE_FIELD_PASSES = {
    Qt.Key.Key_Plus, Qt.Key.Key_Equal, Qt.Key.Key_Minus,
    Qt.Key.Key_BracketLeft, Qt.Key.Key_BracketRight, Qt.Key.Key_F, Qt.Key.Key_S,
}

#: Stored values for preview/wheel_action, in the order they are offered.
WHEEL_ACTIONS = ["scroll", "zoom", "navigate"]


class PreviewDialog(QDialog):
    """Shows a zoomable preview of a single PDF page with navigation and selection."""

    selection_toggled = pyqtSignal(int, bool)  # (page_index, selected)
    rotation_changed = pyqtSignal(int)  # page_index

    def __init__(self, renderer: PdfRenderer, page_index: int,
                 selected_indices: set[int] | None = None, parent=None,
                 wheel_action: str = "scroll"):
        super().__init__(parent)
        self._wheel_action = wheel_action
        self._wheel_accum = 0
        self._renderer = renderer
        self._page_index = page_index
        self._page_count = renderer.page_count
        self._zoom_idx = ZOOM_LEVELS.index(1.0)
        self._fit = False  # while on, the zoom follows the window size
        self._pinch_accum = 0.0
        self._selected_indices: set[int] = selected_indices.copy() if selected_indices else set()

        self.setWindowTitle(self._make_title())
        self.resize(960, 720)
        restore_geometry("preview_geometry", self)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Toolbar
        tb = QHBoxLayout()
        tb.setContentsMargins(6, 4, 6, 4)

        # Navigation buttons
        self._prev_btn = QPushButton("◀")
        self._prev_btn.setToolTip(self.tr("Previous page"))
        self._prev_btn.setFixedWidth(32)
        self._prev_btn.clicked.connect(self._go_prev)
        tb.addWidget(self._prev_btn)

        self._page_input = QLineEdit()
        self._page_input.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._page_input.setFixedWidth(40)
        self._page_input.setToolTip(self.tr("Go to page"))
        self._page_input.setValidator(QIntValidator(1, self._page_count, self))
        self._page_input.returnPressed.connect(self._jump_to_page_input)
        tb.addWidget(self._page_input)

        self._page_total_label = QLabel()
        tb.addWidget(self._page_total_label)

        self._next_btn = QPushButton("▶")
        self._next_btn.setToolTip(self.tr("Next page"))
        self._next_btn.setFixedWidth(32)
        self._next_btn.clicked.connect(self._go_next)
        tb.addWidget(self._next_btn)

        tb.addSpacing(16)

        # Zoom controls
        self._zoom_out_btn = QPushButton("−")
        self._zoom_out_btn.setFixedWidth(32)
        self._zoom_out_btn.clicked.connect(self._zoom_out)
        tb.addWidget(self._zoom_out_btn)

        self._zoom_label = QLabel()
        self._zoom_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._zoom_label.setFixedWidth(60)
        tb.addWidget(self._zoom_label)

        self._zoom_in_btn = QPushButton("+")
        self._zoom_in_btn.setFixedWidth(32)
        self._zoom_in_btn.clicked.connect(self._zoom_in)
        tb.addWidget(self._zoom_in_btn)

        reset_btn = QPushButton(self.tr("Reset"))
        reset_btn.setToolTip(f"{reset_btn.text()}  ({RESET_KEY})")
        reset_btn.clicked.connect(self._zoom_reset)
        tb.addWidget(reset_btn)

        self._fit_btn = QPushButton("\u26f6")
        self._fit_btn.setToolTip(f"{self.tr('Fit to window')}  ({FIT_KEY})")
        self._fit_btn.setFixedWidth(32)
        self._fit_btn.setCheckable(True)
        self._fit_btn.clicked.connect(self._set_fit)
        tb.addWidget(self._fit_btn)

        tb.addSpacing(16)

        # Rotation controls
        rotate_left_btn = QPushButton("\u21ba")
        rotate_left_btn.setToolTip(self.tr("Rotate left  ([)"))
        rotate_left_btn.setFixedWidth(32)
        rotate_left_btn.clicked.connect(self._rotate_left)
        tb.addWidget(rotate_left_btn)

        rotate_right_btn = QPushButton("\u21bb")
        rotate_right_btn.setToolTip(self.tr("Rotate right  (])"))
        rotate_right_btn.setFixedWidth(32)
        rotate_right_btn.clicked.connect(self._rotate_right)
        tb.addWidget(rotate_right_btn)

        tb.addStretch()

        # Selection checkbox (top-right)
        self._select_cb = QCheckBox(self.tr("Select for export"))
        self._select_cb.setToolTip(f"{self._select_cb.text()}  ({SELECT_KEY})")
        self._select_cb.setChecked(self._page_index in self._selected_indices)
        self._select_cb.toggled.connect(self._on_selection_toggled)
        tb.addWidget(self._select_cb)

        layout.addLayout(tb)

        for button, name in (
            (self._prev_btn, "go-previous"),
            (self._next_btn, "go-next"),
            (self._zoom_out_btn, "zoom-out"),
            (self._zoom_in_btn, "zoom-in"),
            (self._fit_btn, "zoom-fit"),
            (rotate_left_btn, "rotate-left"),
            (rotate_right_btn, "rotate-right"),
        ):
            glyphs.apply(button, name)

        # Otherwise Enter in the page field would also click the dialog's
        # default button, which Qt makes the first one: "previous page".
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)

        # Scroll area with image
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._scroll)

        self._image_label = QLabel()
        self._image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._scroll.setWidget(self._image_label)

        # Two-finger pinch on a touchpad arrives as a native gesture targeted
        # at the viewport under the cursor, not at this dialog, so it's
        # caught with an event filter rather than an event()/wheelEvent()
        # override here.
        self._scroll.viewport().installEventFilter(self)
        # The page field is filtered for the shortcut keys it would otherwise swallow.
        self._page_input.installEventFilter(self)

        # Resizing sends a burst of events; re-render at most once per
        # interval, as a heavy page can take a while.
        self._refit_timer = QTimer(self)
        self._refit_timer.setSingleShot(True)
        self._refit_timer.setInterval(30)
        self._refit_timer.timeout.connect(self._refit)

        # Dragging with the left button pans the page. The hand cursor shows
        # only when there's somewhere to pan to, which changes with the zoom,
        # the page, and the window size, all of which re-range the scrollbars.
        self._pan_origin = None  # (global press point, h value, v value)
        for bar in (self._scroll.horizontalScrollBar(), self._scroll.verticalScrollBar()):
            bar.rangeChanged.connect(self._update_pan_cursor)

        # Keyboard shortcuts
        QShortcut(QKeySequence(Qt.Key.Key_Left), self, self._go_prev)
        QShortcut(QKeySequence(Qt.Key.Key_Right), self, self._go_next)
        QShortcut(QKeySequence(Qt.Key.Key_Home), self, self._go_first)
        QShortcut(QKeySequence(Qt.Key.Key_End), self, self._go_last)
        QShortcut(QKeySequence(ROTATE_LEFT_KEY), self, self._rotate_left)
        QShortcut(QKeySequence(ROTATE_RIGHT_KEY), self, self._rotate_right)
        QShortcut(QKeySequence(RESET_KEY), self, self._zoom_reset)
        QShortcut(QKeySequence(SHORTCUTS_KEY), self, self._show_shortcuts)
        for key, toggle in ((FIT_KEY, self._fit_btn.click),
                            (SELECT_KEY, self._select_cb.toggle)):
            # Holding a toggle's key down must not make it flicker.
            QShortcut(QKeySequence(key), self, toggle).setAutoRepeat(False)
        for key in ZOOM_IN_KEYS:
            QShortcut(QKeySequence(key), self, self._zoom_in)
        for key in ZOOM_OUT_KEYS:
            QShortcut(QKeySequence(key), self, self._zoom_out)

        self._render()
        self._update_nav()

        # Start on the page, not in the page field, which would take the
        # arrow, Home and End keys for its text cursor.
        self._scroll.setFocus()

    def _show_shortcuts(self):
        ShortcutsDialog(self).exec()

    def _make_title(self) -> str:
        return self.tr("Page {0} / {1} Preview").format(
            self._page_index + 1, self._page_count
        )

    def _update_nav(self):
        if self._prev_btn.hasFocus() and self._page_index == 0:
            # Disabling it would pass the focus on to the page field.
            self._scroll.setFocus()
        self._prev_btn.setEnabled(self._page_index > 0)
        self._next_btn.setEnabled(self._page_index < self._page_count - 1)
        self._page_input.setText(str(self._page_index + 1))
        self._page_total_label.setText(f"/ {self._page_count}")
        self.setWindowTitle(self._make_title())

        # Update checkbox without triggering signal
        self._select_cb.blockSignals(True)
        self._select_cb.setChecked(self._page_index in self._selected_indices)
        self._select_cb.blockSignals(False)

    def _go_to_page(self, target: int):
        target = max(0, min(target, self._page_count - 1))
        if target != self._page_index:
            self._page_index = target
            self._render()
        self._update_nav()

    def _go_prev(self):
        self._go_to_page(self._page_index - 1)

    def _go_next(self):
        self._go_to_page(self._page_index + 1)

    def _go_first(self):
        self._go_to_page(0)

    def _go_last(self):
        self._go_to_page(self._page_count - 1)

    def _jump_to_page_input(self):
        try:
            page_num = int(self._page_input.text())
        except ValueError:
            self._update_nav()  # revert to the current page
            return
        self._go_to_page(page_num - 1)
        self._scroll.setFocus()

    def _rotate_left(self):
        self._rotate(-90)

    def _rotate_right(self):
        self._rotate(90)

    def _rotate(self, delta: int):
        self._renderer.rotate(self._page_index, delta)
        self._render()
        self.rotation_changed.emit(self._page_index)

    def done(self, result: int):
        save_geometry("preview_geometry", self)
        super().done(result)

    def _on_selection_toggled(self, checked: bool):
        if checked:
            self._selected_indices.add(self._page_index)
        else:
            self._selected_indices.discard(self._page_index)
        self.selection_toggled.emit(self._page_index, checked)

    def _fit_width(self) -> int:
        """Widest rendering at which the whole page shows without scrollbars."""
        view = self._scroll.maximumViewportSize()
        page = self._renderer.doc[self._page_index].rect
        # One pixel spare: the rendered height may round up.
        by_height = (view.height() - 1) * page.width / page.height
        return max(1, int(min(view.width(), by_height)))

    def _zoom(self) -> float:
        if self._fit:
            return self._fit_width() / BASE_WIDTH
        return ZOOM_LEVELS[self._zoom_idx]

    def _next_zoom_idx(self, step: int) -> int | None:
        """The level one step up (1) or down (-1), or None at the end.

        A fitted page sits between levels, so it steps to the nearest one.
        """
        if self._fit:
            zoom = self._zoom()
            # Half a percent of slack, so a step always changes the label.
            if step > 0:
                return next((i for i, z in enumerate(ZOOM_LEVELS)
                             if z > zoom + 0.005), None)
            return next((i for i in reversed(range(len(ZOOM_LEVELS)))
                         if ZOOM_LEVELS[i] < zoom - 0.005), None)
        idx = self._zoom_idx + step
        return idx if 0 <= idx < len(ZOOM_LEVELS) else None

    def _render(self):
        zoom = self._zoom()
        pixmap = self._renderer.render_page(self._page_index, round(BASE_WIDTH * zoom))
        self._image_label.setPixmap(pixmap)
        self._zoom_label.setText(f"{round(zoom * 100)}%")
        self._zoom_out_btn.setEnabled(self._next_zoom_idx(-1) is not None)
        self._zoom_in_btn.setEnabled(self._next_zoom_idx(1) is not None)
        self._fit_btn.setChecked(self._fit)

    def _step_zoom(self, step: int):
        idx = self._next_zoom_idx(step)
        if idx is not None:
            self._zoom_idx = idx
            self._fit = False
            self._render()

    def _zoom_in(self):
        self._step_zoom(1)

    def _zoom_out(self):
        self._step_zoom(-1)

    def _zoom_reset(self):
        self._zoom_idx = ZOOM_LEVELS.index(1.0)
        self._fit = False
        self._render()

    def _set_fit(self, on: bool):
        """Fit the page to the window, or go back to the zoom used before."""
        self._fit = on
        self._render()

    def _refit(self):
        if self._fit and self._image_label.pixmap().width() != self._fit_width():
            self._render()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.BackButton:
            self._go_prev()
            event.accept()
        elif event.button() == Qt.MouseButton.ForwardButton:
            self._go_next()
            event.accept()
        else:
            super().mousePressEvent(event)

    def wheelEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if event.angleDelta().y() > 0:
                self._zoom_in()
            else:
                self._zoom_out()
            event.accept()
        else:
            super().wheelEvent(event)

    def eventFilter(self, obj, event):
        if (obj is self._page_input
                and event.type() == QEvent.Type.ShortcutOverride
                and event.key() in PAGE_FIELD_PASSES):
            # Leave the key to its shortcut.
            event.ignore()
            return True
        elif obj is self._scroll.viewport():
            if event.type() == QEvent.Type.NativeGesture:
                if event.gestureType() == Qt.NativeGestureType.ZoomNativeGesture:
                    self._handle_pinch(event.value())
                    return True
            elif event.type() == QEvent.Type.Resize:
                if self._fit and not self._refit_timer.isActive():
                    self._refit_timer.start()
            elif event.type() == QEvent.Type.Wheel:
                return self._handle_wheel(event)
            elif event.type() in (
                QEvent.Type.MouseButtonPress,
                QEvent.Type.MouseMove,
                QEvent.Type.MouseButtonRelease,
            ):
                return self._handle_pan(event)
        return super().eventFilter(obj, event)

    def _can_pan(self) -> bool:
        return (self._scroll.horizontalScrollBar().maximum() > 0
                or self._scroll.verticalScrollBar().maximum() > 0)

    def _update_pan_cursor(self):
        viewport = self._scroll.viewport()
        if self._pan_origin is not None:
            viewport.setCursor(Qt.CursorShape.ClosedHandCursor)
        elif self._can_pan():
            viewport.setCursor(Qt.CursorShape.OpenHandCursor)
        else:
            viewport.unsetCursor()

    def _handle_pan(self, event) -> bool:
        """Drag the page with the left button; True when consumed."""
        h_bar = self._scroll.horizontalScrollBar()
        v_bar = self._scroll.verticalScrollBar()
        kind = event.type()
        if kind == QEvent.Type.MouseButtonPress:
            if event.button() != Qt.MouseButton.LeftButton or not self._can_pan():
                return False
            self._pan_origin = (event.globalPosition(), h_bar.value(), v_bar.value())
        elif self._pan_origin is None:
            return False
        elif kind == QEvent.Type.MouseMove:
            start, h, v = self._pan_origin
            moved = event.globalPosition() - start
            h_bar.setValue(h - round(moved.x()))
            v_bar.setValue(v - round(moved.y()))
        elif event.button() == Qt.MouseButton.LeftButton:
            self._pan_origin = None
        self._update_pan_cursor()
        event.accept()
        return True

    def _handle_wheel(self, event) -> bool:
        """Zoom or turn pages per the wheel setting; True when consumed.

        Caught on the viewport, before the scroll area turns it into scrolling.
        Ctrl+wheel always zooms, whatever the setting.
        """
        ctrl = event.modifiers() & Qt.KeyboardModifier.ControlModifier
        action = "zoom" if ctrl else self._wheel_action
        if action == "scroll":
            return False

        delta = event.angleDelta().y()
        if delta == 0:
            return False  # sideways scroll: leave it to the scroll area
        if (delta > 0) != (self._wheel_accum > 0):
            self._wheel_accum = 0  # changed direction: start a fresh step
        self._wheel_accum += delta
        while abs(self._wheel_accum) >= WHEEL_STEP:
            up = self._wheel_accum > 0
            self._wheel_accum -= WHEEL_STEP if up else -WHEEL_STEP
            if action == "zoom":
                self._zoom_in() if up else self._zoom_out()
            else:
                self._go_prev() if up else self._go_next()
        event.accept()
        return True

    def _handle_pinch(self, delta: float):
        self._pinch_accum += delta
        while self._pinch_accum >= PINCH_STEP_THRESHOLD:
            self._zoom_in()
            self._pinch_accum -= PINCH_STEP_THRESHOLD
        while self._pinch_accum <= -PINCH_STEP_THRESHOLD:
            self._zoom_out()
            self._pinch_accum += PINCH_STEP_THRESHOLD
