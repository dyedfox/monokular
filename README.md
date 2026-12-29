# Monokular

Monokular — because it does one thing and does it well: export PDF pages as images with a preview option.

## Contents

- [Screenshots](#screenshots)
- [Features](#features)
- [Keyboard Shortcuts](#keyboard-shortcuts)
- [Usage (local)](#usage-local)
- [Build a standalone binary (PyInstaller)](#build-a-standalone-binary-pyinstaller)
- [Install on Arch Linux (AUR)](#install-on-arch-linux-aur)
- [Build from source (PKGBUILD)](#build-from-source-pkgbuild)
- [Linux desktop integration (manual)](#linux-desktop-integration-manual)
- [Requirements](#requirements)

## Screenshots

Select pages from a thumbnail grid and export them as images.

![Main window](screenshots/main.png)

Zoom into any page with a full-size preview.

![Page preview](screenshots/preview.png)

Configure export format, quality, PPI, naming, and more.

![Settings](screenshots/settings.png)

## Features

- Open PDF files via toolbar, drag & drop, or command line
- Selectable page thumbnails in a responsive grid
- Document info: file name and folder, page count and paper size, whether
  the PDF is text or scanned, and its metadata
- Two click modes, switched in the toolbar and remembered: **Select** (a click
  selects a page) and **View** (a click opens its preview)
- Preview pages with zoom (Ctrl+Click or Preview button work in both modes)
- Fit the page to the preview window, and keep it fitted as the window resizes
- Rotate pages in the preview or straight from the toolbar — the grid, the
  preview, and the exported file all follow
- Export selected pages as PNG, JPEG, WEBP or TIFF, or collect them into a
  single PDF
- Configurable quality and PPI (72–1200)
- Jump back to the top of a long document with the floating button or `Home`
- Remembers main and preview window sizes between sessions
- In the preview, the mouse wheel can scroll the page, zoom, or turn pages
  (chosen in Settings)
- On Omarchy, follows the current theme live, uses its UI font and text size
  (`omarchy display text size`) and its Nerd Font icons
- Available in every language Omarchy ships (49 besides English), following
  your system locale

## Keyboard Shortcuts

Press `F1`, or the keyboard button in the toolbar, to see them in the app.

- `Ctrl+O` — Open a PDF
- `Ctrl+E` — Export the selected pages
- `Ctrl+A` / `Ctrl+Shift+A` — Select / deselect all pages
- `S` / `V` — Select mode / view mode
- `Ctrl++` / `Ctrl+-` — Larger / smaller thumbnails
- `Ctrl+Q` — Quit
- `Ctrl+I` — Document info
- `Ctrl+Click` — Preview a page
- `Home` / `End` — Jump to the top or bottom of the thumbnail grid

In the preview window:

- `←` / `→` — Previous / next page
- `[` / `]` — Rotate the page left / right
- `F` — Fit the page to the window, or go back to the previous zoom
- `S` — Select the page for export, or deselect it
- `Wheel` — Scroll the page, zoom, or go to the previous / next page,
  as set in Settings
- `+` / `-` — Zoom in / out (`=` works as `+`)
- `Ctrl+0` — Reset the zoom to 100%
- `Ctrl+Wheel` — Zoom
- Drag with the left mouse button — Move a zoomed-in page around

## Usage (local)

```bash
pip install -r requirements.txt
python main.py
```

Open a PDF from the command line:

```bash
python main.py /path/to/file.pdf
```

## Running the tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

## Build a standalone binary (PyInstaller)

```bash
pip install pyinstaller
pyinstaller monokular.spec
```

The binary will be at `dist/monokular`.

## Install on Arch Linux (AUR)

```bash
yay -S monokular
```

Or manually:

```bash
git clone https://aur.archlinux.org/monokular.git
cd monokular
makepkg -si
```

## Build from source (PKGBUILD)

1. Create a source tarball:

```bash
tar czf monokular-1.0.0.tar.gz --transform='s,^,monokular-1.0.0/,' \
    main.py requirements.txt monokular.desktop PKGBUILD \
    assets/icon.svg app/*.py translations/*.qm
```

2. Build and install:

```bash
makepkg -si
```

After installation, the following files are placed automatically:

- `/usr/bin/monokular` — launcher script
- `/usr/lib/monokular/` — app files
- `/usr/share/applications/monokular.desktop` — desktop entry
- `/usr/share/icons/hicolor/scalable/apps/monokular.svg` — app icon

3. Run:

```bash
monokular
```

## Linux desktop integration (manual)

For local (non-packaged) use, copy the desktop file:

```bash
cp monokular.desktop ~/.local/share/applications/
```

Edit `Exec` and `Icon` paths in the desktop file to point to your local install.

## Translations

Monokular follows your system locale and ships every language Omarchy does,
49 besides English: Arabic, Bengali, Bulgarian, Catalan, Chinese (Simplified),
Chinese (Traditional), Croatian, Czech, Danish, Dutch, Estonian, Filipino,
Finnish, French, German, Greek, Hebrew, Hindi, Hungarian, Icelandic,
Indonesian, Irish, Italian, Japanese, Korean, Latvian, Lithuanian, Malay,
Norwegian Bokmål, Persian, Polish, Portuguese, Portuguese (Brazil), Romanian,
Russian, Serbian, Sinhala, Slovak, Slovenian, Spanish, Swahili, Swedish,
Tamil, Thai, Turkish, Ukrainian, Urdu, Uzbek and Vietnamese. Spanish (Mexico)
uses Spanish. Arabic, Hebrew, Persian and Urdu use a right-to-left layout. If
no catalogue matches your locale the interface stays in English.

Arabic, Bengali, Chinese (both), Filipino, Hebrew, Hindi, Icelandic,
Indonesian, Irish, Japanese, Korean, Malay, Persian, Portuguese (Brazil),
Russian, Sinhala, Swahili, Tamil, Thai, Turkish, Urdu, Uzbek and Vietnamese
were machine-generated and have **not** been reviewed by a native speaker;
corrections are welcome.

To add or correct a language, see [translations/TRANSLATING.md](translations/TRANSLATING.md).

## Requirements

- Python 3.10+
- PyQt6
- PyMuPDF

WEBP and TIFF export needs Qt's extra image-format plugins (`qt6-imageformats`
on Arch). Without them Monokular simply leaves those two entries out of the
format list; PNG, JPEG and PDF always work.
