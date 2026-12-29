import os as _os
import re as _re
import sys as _sys

_NOISE_PATTERNS = _re.compile(
    r"(Failed to create WebGPU Context Provider"
    r"|blink\.mojom\.WidgetHost"
    r"|Blocked aria-hidden on an element"
    r"|preloaded using link preload"
    r"|No ID or name found in config"
    r"|requestStorageAccess: Permission denied"
    r"|ad\.doubleclick\.net)"
)

_os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (
    _os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
    + " --disable-webgpu --enable-unsafe-swiftshader --log-level=3"
    # Some Windows graphics drivers leave a page drawn at its old size after the window changes.
    + (" --disable-direct-composition" if _os.name == "nt" else "")
).strip()

# A windowed .exe has no console at all, so stderr/stdout are None there.
if _sys.stdout is None:
    _sys.stdout = open(_os.devnull, "w")
if _sys.stderr is None:
    _sys.stderr = open(_os.devnull, "w")

_orig_stderr_write = _sys.stderr.write

def _filtered_stderr_write(msg):
    if _NOISE_PATTERNS.search(msg):
        return 0
    return _orig_stderr_write(msg)

_sys.stderr.write = _filtered_stderr_write

def safe_dispose_view(view):
    if view is None:
        return
    try:
        view.page().setDevToolsPage(None)
    except Exception:
        pass
    try:
        view.stop()
    except Exception:
        pass
    try:
        view.setPage(None)
    except Exception:
        pass
    view.hide()
    view.setParent(None)
    view.deleteLater()

"""Eclipse: PyQt6 (Chromium) browser with extensions, bookmarklets, rich media controller, UI animations, and a Gemini sidebar."""
import base64
import html
import json
import random
import shutil
import sys
from pathlib import Path
from urllib.parse import quote_plus, unquote

from PyQt6 import sip
from PyQt6.QtCore import (QBuffer, QByteArray, QEasingCurve, QIODevice, QLockFile, QParallelAnimationGroup,
                          QPropertyAnimation, QRect, QSize, QStandardPaths, Qt, QTimer, QUrl,
                          pyqtSignal)
from PyQt6.QtGui import (QAction, QColor, QDesktopServices, QIcon, QImage,
                         QKeySequence, QPainter, QPen, QPixmap, QShortcut)
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWebEngineCore import (QWebEnginePage, QWebEngineProfile,
                                  QWebEngineScript, QWebEngineSettings,
                                  QWebEngineUrlRequestInfo, QWebEngineUrlRequestInterceptor)
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import (QApplication, QCheckBox, QColorDialog, QComboBox, QDialog,
                             QDialogButtonBox, QDockWidget, QDoubleSpinBox, QFileDialog,
                             QFormLayout, QGraphicsOpacityEffect, QHBoxLayout, QInputDialog, QLabel,
                             QLineEdit, QMainWindow, QMenu, QPlainTextEdit, QProgressBar,
                             QPushButton, QScrollArea, QSizePolicy, QSlider, QSpinBox, QStackedWidget,
                             QTabBar, QTabWidget, QToolBar, QToolButton, QVBoxLayout, QWidget,
                             QWidgetAction)

SEARCH_ENGINES = {
    "DuckDuckGo": "https://duckduckgo.com/?q=",
    "Google": "https://www.google.com/search?q=",
    "Bing": "https://www.bing.com/search?q=",
    "Brave": "https://search.brave.com/search?q=",
}
DATA_DIR = Path.home() / "EclipseData"


def data_path(new, old):
    """Where a data file lives now. Moves it over from its old loose spot the first time."""
    target, source = DATA_DIR / new, Path.home() / old
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.exists() and not target.exists():
            source.rename(target)  # all or nothing: a failed move leaves the original as it was
    except OSError:
        if source.exists():
            return source  # in use (old version still open?): keep using it, try again next start
    return target


SETTINGS_FILE = data_path("settings/settings.json", ".mybrowser_settings_v2.json")
DEFAULTS = {
    "name": "Eclipse", "theme": "Dark", "accent": "#5b8fd6",
    "home": "start", "search": "DuckDuckGo",
    "zoom": 1.0, "toolbar": "Top", "show_home": True,
    "greeting": "", "clock": "24-hour", "show_clock": True, "show_date": True,
    "background": "Space", "wallpaper": "",
    "bg_blur": 0, "bg_dim": 0, "bg_motion": "Drift", "bg_tint": "",
    "bg_vignette": True, "bg_glow_intensity": 100,
    "links": "YouTube | youtube.com\nWikipedia | wikipedia.org\nGitHub | github.com",
    "adblock": True, "dark_sites": False, "restore": False, "bookmarks_bar": True,
    "font_size": 13, "tab_min_width": 160, "tab_radius": 6,
    "tab_close_mode": "Always", "tab_compact": False, "tab_show_index": False,
    "tab_underline_style": "Accent", "auto_suspend_tabs": False,
    "tab_switch_anim": "Fade", "tab_bar_position": "Top",
    "custom_css": "", "allow_bookmarklets": True, "bookmarks_show_icons": True,
    "ui_animations": False, "anim_speed": "Normal", "hover_lift": True,
    "button_ripple_glow": True, "dock_slide_anim": True,
    "always_show_media": False, "media_eq_anim": True, "media_auto_pip_hint": False,
    "do_not_track": True, "block_webrtc_ip": False, "clear_on_exit": False,
    "show_status_bar": True, "compact_toolbar": False, "gemini_auto_capture": False,
    "space_star_density": 90, "space_shooting_stars": True, "space_orbit_rings": True,
    "space_corona_color": "#ffad5c", "tile_hover_style": "Lift + Glow",
    "search_focus_pulse": True, "ui_version": 5,
    "side_visible": True, "side_position": "Left", "side_width": 56, "side_icon_size": 20,
    "side_show_logo": True, "side_show_new_tab": True, "side_show_ai": True,
    "side_show_bookmarks": True, "side_show_downloads": True,
    "side_show_tabs": True, "side_show_notes": True, "side_show_history": True,
    "side_show_screenshot": True, "side_show_fullscreen": True, "side_show_tools": True, "side_style": "Solid",
}
# Values the previous design shipped with. Saved settings still equal to these
# are moved to the new defaults once; anything you changed yourself is kept.
OLD_LOOK = {
    "accent": "#ffad5c",
    "tab_min_width": 130, "tab_radius": 8, "ui_animations": True,
}
BACKGROUNDS = {
    **{n: ("transparent",) * 4 for n in ("Starfield", "Ringed planet", "Solar system", "Eclipse", "Galaxy", "Earth")},
    "Plain": ("transparent",) * 4,
    "Space": ("#000000", "#000000", "#000000", "#000000"),
    "Deep Void": ("#090d1f", "#181036", "#050712", "#0c162d"),
    "Solar Flare": ("#ff9f1c", "#ff4d00", "#590d22", "#14050a"),
    "Pulsar": ("#00f5d4", "#7209b7", "#3a0ca3", "#090b1e"),
    "Quasar": ("#ff4ecd", "#38bdf8", "#4338ca", "#0a071c"),
    "Warp Tunnel": ("#60a5fa", "#a855f7", "#06b6d4", "#040714"),
    "Supernova": ("#ff6b3d", "#b5179e", "#3a0ca3", "#120624"),
    "Nebula": ("#72efdd", "#7400b8", "#4ea8de", "#120b2e"),
    "Event Horizon": ("#ffad5c", "#d9480f", "#2b1608", "#050406"),
    "Andromeda": ("#90e0ef", "#5e60ce", "#c77dff", "#0b1026"),
    "Aurora": ("#8a93a8", "#6d5a96", "#7a5a4c", "#3c4356"),
    "Ocean": ("#4aa3c7", "#1f5f99", "#1d8a7e", "#23406b"),
    "Sunset": ("#f29b6b", "#b0477a", "#8a3b52", "#6b3f78"),
    "Forest": ("#7fa877", "#2f6b4f", "#6b6a3a", "#24473a"),
    "Cyberpunk": ("#ff2a85", "#7928ca", "#00d4ff", "#1a103c"),
    "Catppuccin": ("#cba6f7", "#89b4fa", "#f5c2e7", "#313244"),
}

SPACE_THEMES = {
    "Space": ("#ffad5c", "#2a1b5c99", "#13305e99", "orbit"),
    "Deep Void": ("#60a5fa", "#1e1b4b99", "#0f172a99", "drift"),
    "Solar Flare": ("#ff6b3d", "#7c2d1299", "#450a0a99", "flare"),
    "Pulsar": ("#00f5d4", "#3b076499", "#08334499", "pulse"),
    "Quasar": ("#ff4ecd", "#312e8199", "#4a044e99", "orbit"),
    "Warp Tunnel": ("#38bdf8", "#17255499", "#2e106599", "warp"),
    "Cyberpunk": ("#ff2a85", "#7928ca99", "#00d4ff88", "pulse"),
    "Catppuccin": ("#cba6f7", "#89b4fa88", "#f5c2e788", "orbit"),
}
SESSION_FILE = data_path("session/open_tabs.json", ".mybrowser_session.json")

BLADWIJZERS = data_path("bookmarks/bookmarks.json", ".mijnbrowser_bladwijzers.json")
FOLDER_COLORS_FILE = data_path("bookmarks/folder_colors.json", ".eclipse_folder_colors.json")
NOTES_FILE = data_path("notes/notes.txt", ".eclipse_notes.txt")
FOLDER_COLOR_PRESETS = [
    ("Accent", ""),
    ("Amber", "#ffad5c"),
    ("Coral", "#ff6b6b"),
    ("Emerald", "#34d399"),
    ("Sky", "#38bdf8"),
    ("Violet", "#cba6f7"),
    ("Rose", "#ff4ecd"),
    ("Slate", "#94a3b8"),
]
GEMINI_SITE = "https://gemini.google.com/app"
START_HOST = "start.mybrowser"
SETTINGS_URL = "eclipse://settings"

ICONS = {
    "edit": "M4 20h4L19 9l-4-4L4 16zM13 7l4 4",
    "lock": "M6 11h12v9H6zM9 11V8a3 3 0 0 1 6 0v3",
    "folder": "M3 6h6l2 2h10v11H3z",
    "back": "M19 12H5M11 6l-6 6 6 6",
    "forward": "M5 12h14M13 6l6 6-6 6",
    "reload": "M20 12a8 8 0 1 1-2.4-5.7M20 4v5h-5",
    "home": "M4 11l8-7 8 7M6 10v10h12V10",
    "search": "M17 11a6 6 0 1 1-12 0 6 6 0 1 1 12 0M15.5 15.5L20 20",
    "bookmark": "M7 4h10v16l-5-4-5 4z",
    "bookmarks": "M5 4h4v16H5zM11 4h4v16h-4zM17 5l3 .6-2.6 14-3-.6",
    "script": "M8 7l-4 5 4 5M16 7l4 5-4 5M13 5l-2 14",
    "media": "M9 18V5l12-2v13M9 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0zM21 16a3 3 0 1 1-6 0 3 3 0 0 1 6 0z",
    "play": "M6 4l14 8-14 8z",
    "pause": "M6 4h4v16H6zM14 4h4v16h-4z",
    "prev": "M19 5l-10 7 10 7V5zM5 5v14",
    "next": "M5 5l10 7-10 7V5zM19 5v14",
    "mute": "M11 5L6 9H2v6h4l5 4V5zM23 9l-6 6M17 9l6 6",
    "unmute": "M11 5L6 9H2v6h4l5 4V5zM15.5 8.5a5 5 0 0 1 0 7M19 5a10 10 0 0 1 0 14",
    "pip": "M3 5h18v14H3zM12 12h7v5h-7z",
    "loop": "M17 2l4 4-4 4M3 11v-1a4 4 0 0 1 4-4h14M7 22l-4-4 4-4M21 13v1a4 4 0 0 1-4 4H3",
    "menu": "M4 7h16M4 12h16M4 17h16",
    "plus": "M12 5v14M5 12h14",
    "assistant": "M12 3l2.2 6.8L21 12l-6.8 2.2L12 21l-2.2-6.8L3 12l6.8-2.2z",
    "settings": "M4 7h9M17 7h3M4 17h3M11 17h9M17 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0M11 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0",
    "camera": "M4 8h4l2-3h4l2 3h4v11H4zM15 13a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
    "save": "M12 4v11M7 11l5 5 5-5M5 20h14",
    "tabs": "M4 6h16v12H4zM4 10h16M9 6v4",
    "notes": "M5 4h14v16H5zM8 9h8M8 13h8M8 17h5",
    "history": "M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5M12 7v5l3 2",
    "fullscreen": "M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5",
    "eye": "M2 12s4-7 10-7 10 7 10 7-4 7-10 7-10-7-10-7zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z",
}

_ICON_CACHE = {}
_WALLPAPER_CACHE = {}


def make_moon_pixmap(size=64, accent="#ffad5c", bg="#141622"):
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
      <rect width="64" height="64" rx="16" fill="{bg}"/>
      <circle cx="32" cy="32" r="18" fill="{accent}"/>
      <circle cx="39" cy="27" r="15" fill="{bg}"/>
    </svg>'''
    px = QPixmap(size, size)
    px.fill(Qt.GlobalColor.transparent)
    p = QPainter(px)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    QSvgRenderer(QByteArray(svg.encode())).render(p)
    p.end()
    return px


def logo_color(c):
    """The moon stays orange unless you pick your own accent."""
    return "#ffad5c" if c["accent"] == DEFAULTS["accent"] else c["accent"]


def make_moon_icon(accent="#ffad5c", bg="#141622"):
    return QIcon(make_moon_pixmap(64, accent, bg))


def icon(name, color):
    key = (name, color)
    cached = _ICON_CACHE.get(key)
    if cached is not None:
        return cached
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        f'stroke="{color}" stroke-width="1.8" stroke-linecap="round" '
        f'stroke-linejoin="round"><path d="{ICONS[name]}"/></svg>'
    )
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    qicon = QIcon(pixmap)
    _ICON_CACHE[key] = qicon
    return qicon


def ui_art(color):
    """Qt stylesheets can't load data: URLs, so the few small glyphs are written to disk."""
    folder = DATA_DIR / "ui"
    folder.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(Path.home() / ".eclipse_ui", ignore_errors=True)  # old spot, only holds icons
    shapes = {
        "close": (color, "M5 5l6 6M11 5l-6 6"),
        "down": (color, "M4 6l4 4 4-4"),
        "up": (color, "M4 10l4-4 4 4"),
        "check": ("#ffffff", "M3.5 8.5l3 3 6-7"),
    }
    paths = {}
    for name, (stroke, d) in shapes.items():
        file = folder / f"{name}.svg"
        file.write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16" '
            f'fill="none" stroke="{stroke}" stroke-width="1.6"><path d="{d}"/></svg>',
            encoding="utf-8",
        )
        paths[name] = file.as_posix()
    return paths


# ---- Page tools: edit any web page for fun. Changes are local and vanish on reload. ----
EDIT_TEXT_JS = r"""
(function () {
  function stop(say) {
    document.body.contentEditable = 'false';
    document.designMode = 'off';
    document.removeEventListener('keydown', window.__eclipseKeys, true);
    delete window.__eclipseKeys;
    if (say) setTimeout(function () { alert('\uD83D\uDD12 Editing turned off!'); }, 0);
  }
  if (window.__eclipseKeys) { stop(true); return; }
  window.__eclipseKeys = function (e) {
    if (e.key === 'Enter' || e.key === 'Escape') { e.preventDefault(); stop(true); }
  };
  document.body.contentEditable = 'true';
  document.designMode = 'on';
  document.addEventListener('keydown', window.__eclipseKeys, true);
  alert('\u270D\uFE0F You can now edit the page! Press Enter or Escape to stop.');
})();
"""

CHANGE_TEXT_JS = r"""
(function (newText) {
  var walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT), node;
  while ((node = walker.nextNode())) {
    var tag = node.parentNode.nodeName;
    if (tag !== 'SCRIPT' && tag !== 'STYLE' && tag !== 'NOSCRIPT' && node.nodeValue.trim() !== '') {
      node.nodeValue = newText;
    }
  }
  alert('All text has been changed!');
})
"""

CHANGE_IMAGES_JS = r"""
(function (url) {
  document.querySelectorAll('picture source').forEach(function (s) { s.remove(); });
  document.querySelectorAll('img').forEach(function (img) { img.srcset = ''; img.src = url; });
  document.querySelectorAll('*').forEach(function (el) {
    if (getComputedStyle(el).backgroundImage.indexOf('url(') !== -1) {
      el.style.backgroundImage = 'url(' + JSON.stringify(url) + ')';
      el.style.backgroundSize = 'cover';
    }
  });
  alert('All images have been changed!');
})
"""


def is_bookmarklet(url_or_text):
    return url_or_text.strip().lower().startswith("javascript:")


def naar_url(tekst, search):
    tekst = tekst.strip()
    if not tekst:
        return QUrl()
    if tekst == SETTINGS_URL:
        return QUrl(SETTINGS_URL)
    if "://" in tekst:
        return QUrl(tekst)
    if " " not in tekst and ("." in tekst or tekst.startswith("localhost")):
        return QUrl("https://" + tekst)
    return QUrl(SEARCH_ENGINES[search] + quote_plus(tekst))


def load_settings():
    try:
        saved = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        if saved.get("name") == "My Browser":
            saved.update(name="Eclipse", background="Space", accent="#ffad5c", theme="Dark")
        version = saved.get("ui_version", 1)
        if version < 2:
            saved = {k: v for k, v in saved.items() if not (k in OLD_LOOK and v == OLD_LOOK[k])}
        elif version < 4:
            # Undo what the first redesign switched off on the new tab page.
            for key, value in (("background", "Plain"), ("background", "Starfield"),
                               ("show_clock", False), ("show_date", False)):
                if saved.get(key) == value:
                    del saved[key]
        if version < 5:
            for key, value in (("side_width", 40), ("side_icon_size", 18), ("side_show_logo", False),
                               ("side_show_new_tab", False), ("side_show_tabs", False),
                               ("side_show_screenshot", False), ("side_show_fullscreen", False)):
                if saved.get(key) == value:
                    del saved[key]
        saved["ui_version"] = 5
        return {**DEFAULTS, **saved}
    except (OSError, ValueError, TypeError):
        return dict(DEFAULTS)


def wallpaper_data(path):
    if not path:
        return ""
    p = Path(path)
    try:
        mtime = p.stat().st_mtime_ns
    except OSError:
        return ""
    key = (str(p), mtime)
    if key in _WALLPAPER_CACHE:
        return _WALLPAPER_CACHE[key]
    image = QImage(str(p))
    if image.isNull():
        return ""
    # Sharpest version that still fits: setHtml() silently fails on pages over 2 MB.
    for width, quality in ((3840, 92), (3840, 85), (2560, 90), (2560, 82), (1920, 85), (1920, 72), (1280, 72)):
        scaled = image
        if image.width() > width:
            scaled = image.scaledToWidth(width, Qt.TransformationMode.SmoothTransformation)
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        scaled.save(buf, "JPG", quality)
        url = "url(data:image/jpeg;base64," + base64.b64encode(bytes(buf.data())).decode() + ")"
        if len(url) < 1_500_000:
            break
    _WALLPAPER_CACHE[key] = url
    return url


def star_field(density=180):
    rng = random.Random(7)
    stars = "".join(
        f"<circle cx='{rng.randrange(1280)}' cy='{rng.randrange(720)}' "
        f"r='{rng.choice((0.7, 1.0, 1.5))}' fill='white' "
        f"opacity='{rng.uniform(0.35, 1):.2f}'/>"
        for _ in range(max(20, min(600, int(density))))
    )
    svg = f"<svg xmlns='http://www.w3.org/2000/svg' width='1280' height='720'>{stars}</svg>"
    return "url(data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode() + ")"


def link_tiles(text):
    tiles = []
    for line in text.splitlines()[:8]:
        name, _, address = line.partition("|")
        name, address = name.strip(), address.strip()
        if not name or not address:
            continue
        if "://" not in address:
            address = "https://" + address
        if not address.startswith(("http://", "https://")):
            continue
        tiles.append(
            f'<a href="{html.escape(address)}"><b>{html.escape(name[0].upper())}</b>'
            f'{html.escape(name)}</a>'
        )
    return "".join(tiles)


SCENES = ("Starfield", "Ringed planet", "Solar system", "Eclipse", "Galaxy", "Earth")

SCENE_JS = r'''
const cv = document.getElementById("sky"), g = cv.getContext("2d"), TAU = Math.PI * 2;
const still = O.motion === "Static";
let W = 0, H = 0, D = 1, mx = 0, my = 0, tx = 0, ty = 0, meteor = null, nextMeteor = 2.5, last = 0;
let seed = 11;
const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
const gauss = () => (rnd() + rnd() + rnd() - 1.5) / 1.5;
const rgba = (hex, a) => `rgba(${parseInt(hex.slice(1, 3), 16)},${parseInt(hex.slice(3, 5), 16)},${parseInt(hex.slice(5, 7), 16)},${a})`;
const layer = (w, h) => { const c = document.createElement("canvas"); c.width = Math.max(1, w); c.height = Math.max(1, h); return [c, c.getContext("2d")]; };

function disc(c, x, y, r, fill) { c.fillStyle = fill; c.beginPath(); c.arc(x, y, r, 0, TAU); c.fill(); }
const glows = new Map();
function glow(c, x, y, r0, r1, color, alpha) {
  if (alpha <= 0 || r1 <= 0) return;
  if (r1 < 90) {                            // the many small ones, mostly around stars
    const inner = Math.round(r0 / r1 * 20) / 20, key = color + inner;
    let sprite = glows.get(key);
    if (!sprite) {
      const [cv2, k] = layer(256, 256), gr = k.createRadialGradient(128, 128, inner * 128, 128, 128, 128);
      gr.addColorStop(0, rgba(color, 1)); gr.addColorStop(.45, rgba(color, .32)); gr.addColorStop(1, rgba(color, 0));
      disc(k, 128, 128, 128, gr); glows.set(key, sprite = cv2);
    }
    const before = c.globalAlpha;
    c.globalAlpha = before * Math.min(1, alpha); c.drawImage(sprite, x - r1, y - r1, r1 * 2, r1 * 2); c.globalAlpha = before;
    return;
  }
  const gr = c.createRadialGradient(x, y, r0, x, y, r1);
  gr.addColorStop(0, rgba(color, alpha)); gr.addColorStop(.45, rgba(color, alpha * .32)); gr.addColorStop(1, rgba(color, 0));
  disc(c, x, y, r1, gr);
}

// Smooth fractal noise, for gas clouds, continents and weather.
const hash = (x, y) => { let n = Math.imul(x, 374761393) + Math.imul(y, 668265263); n = Math.imul(n ^ (n >>> 13), 1274126177); return ((n ^ (n >>> 16)) >>> 0) / 4294967296; };
function noise(x, y) {
  const xi = Math.floor(x), yi = Math.floor(y), u = x - xi, v = y - yi, a = u * u * (3 - 2 * u), b = v * v * (3 - 2 * v);
  const top = hash(xi, yi) + (hash(xi + 1, yi) - hash(xi, yi)) * a, low = hash(xi, yi + 1) + (hash(xi + 1, yi + 1) - hash(xi, yi + 1)) * a;
  return top + (low - top) * b;
}
function fbm(x, y, n = 5) { let sum = 0, amp = .5; for (let i = 0; i < n; i++) { sum += amp * noise(x, y); x *= 2.03; y *= 2.03; amp *= .5; } return sum; }
const clamp = v => v < 0 ? 0 : v > 1 ? 1 : v;
// Fills a w by h image pixel by pixel; shade(x, y) returns [r, g, b, a].
function texture(w, h, shade) {
  const [c, k] = layer(Math.ceil(w), Math.ceil(h)), img = k.createImageData(c.width, c.height);
  for (let y = 0, i = 0; y < c.height; y++) for (let x = 0; x < c.width; x++, i += 4) img.data.set(shade(x, y), i);
  k.putImageData(img, 0, 0); return c;
}

// Nebula, milky way and faint stars are painted once per window size, then reused every frame.
let backdrop = null, bright = [];
function paintClouds() {
  const [c, k] = layer((W + 80) * D, (H + 80) * D), w = W + 80, h = H + 80, q = Math.max(1, Math.max(w, h) / 1400), f = 2.6 / Math.max(w, h);
  const spots = [[.85, .18, .5], [0, .72, .45], [.88, 1, .52], [.55, .55, .55]];
  const cols = O.tints.map(hex => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16)));
  const art = texture(w / q, h / q, (px, py) => {
    const x = px * q, y = py * q, X = x * f, Y = y * f;
    const wx = fbm(X + 3, Y + 8, 4) * 2.4, wy = fbm(X + 9, Y + 2, 4) * 2.4;
    const n = fbm(X + wx, Y + wy, 6), silk = Math.pow(1 - Math.abs(fbm(X * 1.4 + wy, Y * 2.2 + wx, 5) * 2 - 1), 6);
    const col = [0, 0, 0]; let sum = 0;
    spots.forEach(([sx, sy, r], i) => {
      const dx = x / w - sx + (wx - 1.1) * .22, dy = y / h - sy + (wy - 1.1) * .22, a = Math.exp(-(dx * dx + dy * dy) / (r * r * .3));
      sum += a; cols[i].forEach((v, j) => col[j] += v * a);
    });
    const light = .65 + n * .8 + silk * .45, grain = (hash(px, py) - .5) * 4;   // grain hides colour banding
    return [...col.map(v => v / (sum || 1) * light + grain), 255 * clamp(sum * (.25 + n * 1.1 + silk * .35) - .12)];
  });
  k.imageSmoothingQuality = "high"; k.drawImage(art, 0, 0, c.width, c.height);
  backdrop = c; bright = [];
}
function paintBackdrop() {
  seed = 11;
  if (O.scene === "Clouds") return paintClouds();
  const M = 40, [c, k] = layer((W + M * 2) * D, (H + M * 2) * D);
  k.scale(D, D);
  const w = W + M * 2, h = H + M * 2;
  const base = k.createLinearGradient(0, 0, w * .3, h);
  base.addColorStop(0, "#04050c"); base.addColorStop(1, "#0a0c1c");
  k.fillStyle = base; k.fillRect(0, 0, w, h);
  k.globalCompositeOperation = "lighter";
  const [a, b] = O.tints;
  [[.14, .82, a], [.88, .14, b]].forEach(([px, py, col]) => {
    for (let i = 0; i < 26; i++)
      glow(k, px * w + gauss() * w * .24, py * h + gauss() * h * .24, 0, (.06 + rnd() * .2) * w, col, .05 + rnd() * .05);
  });
  // wispy gas clouds with dark dust lanes running through them
  const rgb = hex => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));
  const ca = rgb(a), cb = rgb(b), q = Math.max(1, Math.max(w, h) / 1400), f = 3.2 / Math.max(w, h);
  const gas = texture(w / q, h / q, (px, py) => {
    const x = px * q, y = py * q, X = x * f, Y = y * f;
    const wx = fbm(X + 7, Y + 3, 4) * 2.2, wy = fbm(X + 1, Y + 9, 4) * 2.2;
    const n = clamp((fbm(X + wx, Y + wy, 6) - .42) * 3.2);
    const u = x / w, band = Math.exp(-Math.pow((y / h - (.95 - u * .9)) / .24, 2));
    const near = Math.max(band, Math.exp(-((u - .14) ** 2 + (y / h - .82) ** 2) * 9), Math.exp(-((u - .88) ** 2 + (y / h - .14) ** 2) * 9));
    const mix = clamp((fbm(X * 1.7 + 20, Y * 1.7, 3) - .3) * 2.5), dust = 1 - clamp((fbm(X * 2.6 + wy, Y * 2.6 + wx, 5) - .5) * 5) * .8;
    const col = ca.map((v, i) => Math.min(255, (v + (cb[i] - v) * mix) * (1 + n * 1.6)));
    return [col[0], col[1], col[2], 255 * clamp(n * near * dust * .95)];
  });
  k.imageSmoothingQuality = "high"; k.drawImage(gas, 0, 0, w, h);
  for (let i = 0; i < 6000; i++) {          // fine star dust, thickest along the band
    const u = rnd();
    k.globalAlpha = .1 + rnd() * .5; disc(k, u * w, h * (.95 - u * .9) + gauss() * h * .2, rnd() * .55 + .15, "#e6ecff");
  }
  for (let i = 0; i < 1500; i++) {          // milky way band
    const u = rnd(), x = u * w, y = h * (.95 - u * .9) + gauss() * h * .13;
    k.globalAlpha = .12 + rnd() * .45; disc(k, x, y, rnd() * .9 + .2, rnd() < .2 ? "#ffdcb0" : "#c9d4ff");
  }
  for (let i = 0; i < 10; i++) { const u = rnd(); k.globalAlpha = 1; glow(k, u * w, h * (.95 - u * .9), 0, w * .09, "#6a6fb0", .07); }
  const n = O.stars * 7;
  for (let i = 0; i < n; i++) {
    k.globalAlpha = .15 + rnd() * .6; disc(k, rnd() * w, rnd() * h, rnd() * rnd() * 1.1 + .2, "#dfe6ff");
  }
  backdrop = c;
  bright = Array.from({length: Math.round(O.stars * .9)}, () => ({x: rnd(), y: rnd(), r: rnd() * rnd() * 1.6 + .6,
    d: rnd() * .8 + .2, p: rnd() * TAU, c: ["#ffffff", "#bcd0ff", "#ffe2b8"][(rnd() * 3) | 0]}));
}

function sky(t) {
  g.drawImage(backdrop, Math.round(-40 + mx * 16), Math.round(-40 + my * 10), W + 80, H + 80);
  for (const s of bright) {
    const x = ((s.x * W + t * 2.5 * s.d + mx * 40 * s.d) % W + W) % W, y = s.y * H + my * 26 * s.d;
    const tw = .65 + .35 * Math.sin(t * (1 + s.d * 2) + s.p);
    g.globalAlpha = tw; disc(g, x, y, s.r * .8, s.c);
    if (s.r > 1.55) {                        // the brightest few get a soft halo and cross
      glow(g, x, y, 0, s.r * 7, s.c, .28 * tw);
      g.fillStyle = rgba(s.c, .4 * tw); g.fillRect(x - s.r * 5, y - .4, s.r * 10, .8); g.fillRect(x - .4, y - s.r * 5, .8, s.r * 10);
    }
  }
  g.globalAlpha = 1;
}

function shootingStar(t) {
  if (!O.meteors || still) return;
  if (!meteor && t > nextMeteor) meteor = {t, x: W * (.05 + Math.random() * .65), y: H * Math.random() * .35};
  if (!meteor) return;
  const k = (t - meteor.t) / 1.1;
  if (k >= 1 || k < 0) { meteor = null; nextMeteor = t + 3 + Math.random() * 6; return; }
  const x = meteor.x + k * 460, y = meteor.y + k * 190, a = Math.sin(k * Math.PI);
  const tail = g.createLinearGradient(x - 170, y - 70, x, y);
  tail.addColorStop(0, "rgba(160,190,255,0)"); tail.addColorStop(1, "rgba(255,255,255," + a + ")");
  g.strokeStyle = tail; g.lineWidth = 2; g.lineCap = "round"; g.beginPath(); g.moveTo(x - 170, y - 70); g.lineTo(x, y); g.stroke();
  glow(g, x, y, 0, 14, "#dbe6ff", a * .8);
}

// A sphere lit from the direction (lx, ly), with optional surface painting and atmosphere.
function sphere(x, y, r, lit, mid, dark, lx, ly, surface, air) {
  if (air) glow(g, x, y, r * .96, r * 1.3, air, .45);
  g.save(); g.beginPath(); g.arc(x, y, r, 0, TAU); g.clip();
  g.fillStyle = mid; g.fillRect(x - r, y - r, r * 2, r * 2);
  if (surface) surface();
  const s = g.createRadialGradient(x + lx * r * .55, y + ly * r * .55, r * .05, x + lx * r * .2, y + ly * r * .2, r * 1.3);
  s.addColorStop(0, rgba(lit, .5)); s.addColorStop(.35, rgba(mid, 0)); s.addColorStop(.72, rgba(dark, .72)); s.addColorStop(1, rgba(dark, .96));
  g.fillStyle = s; g.fillRect(x - r, y - r, r * 2, r * 2);
  g.restore();
}

function bands(x, y, r, t, list) {
  list.forEach(([off, height, col], i) => {
    g.fillStyle = col; g.beginPath(); g.moveTo(x - r, y + off * r);
    for (let u = -1; u <= 1.01; u += .1) g.lineTo(x + u * r, y + (off + Math.sin(u * 5 + i + t * .15) * .018 + u * u * .06) * r);
    for (let u = 1; u >= -1.01; u -= .1) g.lineTo(x + u * r, y + (off + height + Math.sin(u * 4 + i * 2 + t * .12) * .022 + u * u * .06) * r);
    g.fill();
  });
}

const BANDS = [[-.82, .14, "#a9764f"], [-.56, .2, "#e8c79a"], [-.28, .08, "#9a6343"], [-.12, .2, "#d9ab78"],
               [.16, .07, "#8f573c"], [.3, .2, "#e3bd8d"], [.62, .16, "#b07c54"]];
let galaxy = null, galaxyR = 0, belt = null, land = null, skin = null;

function paintGalaxy(R) {
  seed = 5;
  const [c, k] = layer(R * 2 * D, R * 2 * D);
  k.scale(D, D); k.globalCompositeOperation = "lighter";
  for (let i = 0; i < 16000; i++) {
    const t = Math.pow(rnd(), 1.25), a = (i % 4) * TAU / 4 + t * 5.4 + gauss() * (.55 - t * .25);
    const x = R + Math.cos(a) * t * R * .94 + gauss() * 8, y = R + Math.sin(a) * t * R * .94 + gauss() * 8;
    k.globalAlpha = Math.min(1, (1.15 - t * .7) * (.4 + rnd() * .6));
    disc(k, x, y, rnd() * rnd() * 1.8 + .35, t < .18 ? "#ffe6bf" : ["#9fb6ff", "#cdd8ff", "#c39bf0", "#ff9fc0"][(rnd() * rnd() * 4) | 0]);
  }
  k.globalAlpha = 1;
  for (let i = 0; i < 40; i++) {
    const t = .15 + rnd() * .65, a = (i % 4) * TAU / 4 + t * 5.4;
    glow(k, R + Math.cos(a) * t * R * .94, R + Math.sin(a) * t * R * .94, 0, R * .13, i % 3 ? "#4b5fc8" : "#8a4fb0", .11);
  }
  galaxy = c; galaxyR = R;
}

const scenes = {
  "Starfield": () => {},
  "Clouds": () => {},
  "Ringed planet": t => {
    const r = Math.min(W, H) * .25, x = W * .8 + mx * 18, y = H * .74 + my * 12 + Math.sin(t * .22) * 5;
    const ring = (from, to) => {
      for (let i = 0; i < 26; i++) {
        const k = 1.36 + i * .032;
        if (i === 15 || i === 16) continue;   // the gap in the rings
        g.strokeStyle = rgba(i % 5 === 0 ? "#f3ddb8" : i % 3 ? "#c4a47c" : "#8e765c", .22 + .5 * Math.abs(Math.sin(i * 1.9)));
        g.lineWidth = r * .034; g.beginPath(); g.ellipse(x, y, r * k, r * k * .27, -.3, from, to); g.stroke();
      }
    };
    const moon = front => {
      const a = t * .2; if ((Math.sin(a) > 0) !== front) return;
      sphere(x + Math.cos(a) * r * 2.5, y + Math.sin(a) * r * .8 - Math.cos(a) * r * .55, r * .11,
             "#ffffff", "#aeb1bf", "#05060f", -.8, -.5);
    };
    moon(false); ring(Math.PI, TAU);
    sphere(x, y, r, "#fff0d6", "#c99569", "#07060f", -.8, -.5, () => {
      bands(x, y, r, t, BANDS);
      if (!skin) skin = texture(512, 512, (u, v) => {
        const n = fbm(u / 90 + fbm(u / 40, v / 14, 4) * 2, v / 13, 6) - .5, c = n > 0 ? 255 : 40;
        return [c, c * .85, c * .65, Math.min(150, Math.abs(n) * 430)];
      });
      g.drawImage(skin, x - r, y - r, r * 2, r * 2);
      disc(g, x + Math.cos(t * .05) * r * .5, y + r * .24, r * .09, "#a5553d");
      g.strokeStyle = "rgba(20,10,10,.45)"; g.lineWidth = r * .14;       // ring shadow on the planet
      g.beginPath(); g.ellipse(x, y + r * .3, r * 1.45, r * .36, -.3, Math.PI, TAU); g.stroke();
    }, "#e8b890");
    ring(0, Math.PI); moon(true);
  },
  "Solar system": t => {
    const x = W * .5 + mx * 14, y = H * .68 + my * 8, u = Math.min(W * .5, H * .85) / 7;
    if (!belt) belt = Array.from({length: 320}, () => ({a: rnd() * TAU, d: 4.4 + gauss() * .25, r: rnd() * 1.1 + .3}));
    const list = [[1.4, 5, "#b0a49a", "#e8ddd2", .42], [2.1, 9, "#d8a45f", "#ffe1ad", .3], [2.9, 10, "#3f7fcf", "#bfe0ff", .22],
                  [3.7, 7, "#c1543a", "#ffb59a", .17], [5.2, 21, "#c99566", "#ffe6c4", .09], [6.4, 16, "#cdb27c", "#fff0c4", .065]];
    if (O.orbits) list.forEach(([d]) => { g.strokeStyle = "rgba(150,165,220,.14)"; g.lineWidth = 1; g.beginPath(); g.ellipse(x, y, d * u, d * u * .36, 0, 0, TAU); g.stroke(); });
    g.globalAlpha = .55;
    for (const s of belt) { const a = s.a + t * .05; disc(g, x + Math.cos(a) * s.d * u, y + Math.sin(a) * s.d * u * .36, s.r, "#a89c8c"); }
    g.globalAlpha = 1;
    const bodies = list.map(([d, size, col, lit, speed], i) => {
      const a = t * speed + i * 2.1;
      return {i, size, col, lit, d, a, speed, x: x + Math.cos(a) * d * u, y: y + Math.sin(a) * d * u * .36};
    });
    const drawSun = () => {
      const pulse = 1 + Math.sin(t * 1.3) * .03;
      glow(g, x, y, u * .2, u * 2.1 * pulse, "#ff9d3c", .5); glow(g, x, y, 0, u * .85, "#ffd27a", .9);
      const core = g.createRadialGradient(x - u * .12, y - u * .12, 0, x, y, u * .45);
      core.addColorStop(0, "#fffbe8"); core.addColorStop(.6, "#ffd062"); core.addColorStop(1, "#f08a24");
      disc(g, x, y, u * .45, core);
    };
    const draw = b => {
      g.strokeStyle = rgba(b.lit, .28); g.lineWidth = Math.max(1, b.size * .22);
      g.beginPath(); g.ellipse(x, y, b.d * u, b.d * u * .36, 0, b.a - .5, b.a); g.stroke();
      const dx = x - b.x, dy = y - b.y, len = Math.hypot(dx, dy) || 1;
      sphere(b.x, b.y, b.size, b.lit, b.col, "#05060f", dx / len, dy / len, b.i === 4 ? () => bands(b.x, b.y, b.size, t, BANDS) : null);
      if (b.i === 5) { g.strokeStyle = "rgba(235,210,160,.7)"; g.lineWidth = 3; g.beginPath(); g.ellipse(b.x, b.y, b.size * 1.9, b.size * .55, -.3, 0, TAU); g.stroke(); }
    };
    bodies.filter(b => b.y < y).forEach(draw); drawSun(); bodies.filter(b => b.y >= y).forEach(draw);
  },
  "Eclipse": t => {
    const r = Math.min(W, H) * .17, x = W * .5 + mx * 10, y = H * .69 + my * 6;
    const shift = Math.sin(t * .11) * r * 1.5, mxp = x + shift, myp = y + shift * .16;
    const cover = Math.max(0, 1 - Math.abs(shift) / (r * 1.2));
    g.save(); g.globalCompositeOperation = "lighter";
    glow(g, x, y, r * .8, r * 3.1, "#ff8a3d", .22 + cover * .25); glow(g, x, y, r * .9, r * 1.7, "#ffd9a0", .35 + cover * .4);
    const R2 = Math.ceil(r * 2.9), key = "corona" + R2;
    let corona = glows.get(key);
    if (!corona) {                          // corona streamers, painted once
      const [cv2, k] = layer(R2 * 2 * D, R2 * 2 * D);
      k.scale(D, D);
      k.globalCompositeOperation = "lighter";
      for (let i = 0; i < 70; i++) {
        const a = i / 70 * TAU + Math.sin(i * 3.1) * .05;
        const len = r * (.5 + 1.3 * Math.pow(Math.abs(Math.sin(i * 12.9)), 3));
        const x1 = R2 + Math.cos(a) * r * .98, y1 = R2 + Math.sin(a) * r * .98;
        const x2 = R2 + Math.cos(a) * (r + len), y2 = R2 + Math.sin(a) * (r + len);
        const gr = k.createLinearGradient(x1, y1, x2, y2);
        gr.addColorStop(0, rgba("#ffe7c2", .5)); gr.addColorStop(1, "rgba(255,160,80,0)");
        k.strokeStyle = gr; k.lineWidth = r * .05; k.beginPath(); k.moveTo(x1, y1); k.lineTo(x2, y2); k.stroke();
      }
      glows.set(key, corona = cv2);
    }
    g.globalAlpha = cover; g.translate(Math.round(x), Math.round(y)); g.drawImage(corona, -R2, -R2, R2 * 2, R2 * 2); g.globalAlpha = 1;
    g.restore();
    disc(g, x, y, r, "#ffe9bd");
    disc(g, mxp, myp, r * .995, "#06070f");
    g.strokeStyle = rgba("#ffdcab", .25 + cover * .5); g.lineWidth = 1.2; g.beginPath(); g.arc(mxp, myp, r, 0, TAU); g.stroke();
    const edge = Math.abs(shift) / r;       // the diamond ring flash just before and after totality
    if (edge > .03 && edge < .2) {
      const side = shift > 0 ? Math.PI : 0, fx = x + Math.cos(side) * r, fy = y + Math.sin(side) * r;
      glow(g, fx, fy, 0, r * .6, "#ffffff", 1 - Math.abs(edge - .1) * 9);
    }
  },
  "Galaxy": t => {
    const x = W * .5 + mx * 22, y = H * .66 + my * 14, R = Math.round(Math.min(W * .48, H * .8));
    if (!galaxy || galaxyR !== R) paintGalaxy(R);
    g.save(); g.imageSmoothingQuality = "high"; g.translate(x, y); g.rotate(-.22); g.scale(1, .46);
    glow(g, 0, 0, 0, R * .9, "#3b3f92", .28);
    g.rotate(t * .03); g.drawImage(galaxy, -R, -R, R * 2, R * 2); g.restore();
    glow(g, x, y, 0, R * .26, "#ffd59a", .75); glow(g, x, y, 0, R * .07, "#fffaf0", 1);
  },
  "Earth": t => {
    const R = Math.max(W, H) * .95, x = W * .5 + mx * 20, y = H * .76 + R + my * 10;
    glow(g, x, y, R * .985, R * 1.075, "#3f9dff", .75);
    const top = H * .74, tw = W + 80, th = H - top + 30;
    if (!land) {
      const f = 5 / W, q = 1 / Math.min(D, 1.5);
      land = texture(tw / q, th / q, (px, py) => {
        const u = px * q, v = py * q, X = u * f, Y = v * f * 2.2;          // squeezed: we see it at an angle
        const e = fbm(X + fbm(X, Y, 4), Y + fbm(X + 5, Y + 5, 4), 7), grain = fbm(X * 9, Y * 9, 4);
        let col;
        if (e > .52) {
          const dry = clamp((fbm(X * 2 + 40, Y * 2, 4) - .45) * 5), hi = clamp((e - .52) * 7);
          col = [35 + dry * 100 + hi * 50, 85 + dry * 30 + hi * 20, 55 + hi * 25].map(c => c * (.6 + grain * .8));
        } else {
          const depth = clamp((.52 - e) * 7);
          col = [22 - depth * 14, 92 - depth * 55, 150 - depth * 70];
        }
        const cloud = clamp((fbm(X * 1.6 + fbm(X * 3, Y * 3, 4) * 2.5 + 11, Y * 3.2, 6) - .47) * 3.4);
        return [...col.map(c => c + (232 - c) * cloud), 255];
      });
    }
    g.save(); g.beginPath(); g.arc(x, y, R, 0, TAU); g.clip();
    g.imageSmoothingQuality = "high";
    g.drawImage(land, -40 + mx * 20 + Math.sin(t * .03) * 30, top + my * 10, tw, th);
    const limb = g.createRadialGradient(x, y, R * .86, x, y, R);
    limb.addColorStop(0, "rgba(3,8,24,.7)"); limb.addColorStop(.7, "rgba(10,40,90,0)"); limb.addColorStop(1, "rgba(120,190,255,.75)");
    g.fillStyle = limb; g.fillRect(0, 0, W, H);
    glow(g, x, y, R * .8, R * 1.01, "#000000", 0);
    g.restore();
    g.strokeStyle = "rgba(160,215,255,.85)"; g.lineWidth = 1.5; g.beginPath(); g.arc(x, y, R, Math.PI, TAU); g.stroke();
    const sat = (t * .025) % 1.4 - .2, sx = sat * W, sy = H * .66 - Math.sin(sat * Math.PI) * H * .05;
    g.fillStyle = "#cfd8ee"; g.fillRect(sx - 3, sy - 3, 6, 6);
    g.fillStyle = "#5b8fd6"; g.fillRect(sx - 17, sy - 2, 12, 4); g.fillRect(sx + 5, sy - 2, 12, 4);
  }
};

function paint(t) {
  mx += (tx - mx) * .08; my += (ty - my) * .08;
  sky(t); shootingStar(t); scenes[O.scene](t);
}
function frame(ms) {
  requestAnimationFrame(frame);
  if (ms - last < 32) return;               // 30 fps is plenty, and leaves the CPU for real pages
  last = ms; paint(ms / 1000);
}
function size() {
  D = Math.min(2.5, Math.max(1.5, devicePixelRatio || 1));   // draw at the screen's real pixels
  glows.clear();
  W = Math.max(1, innerWidth); H = Math.max(1, innerHeight); cv.width = W * D; cv.height = H * D; g.setTransform(D, 0, 0, D, 0, 0);
  paintBackdrop(); galaxy = null; land = null; skin = null; paint(still ? 9 : performance.now() / 1000);
}
let resizing = 0;
addEventListener("resize", () => { clearTimeout(resizing); resizing = setTimeout(size, 80); });
if (O.motion === "Parallax") addEventListener("mousemove", e => { tx = e.clientX / W - .5; ty = e.clientY / H - .5; });
size();
if (!still) requestAnimationFrame(frame);
'''


def sky_canvas(c, scene, tints):
    options = json.dumps({
        "scene": scene, "tints": tints, "motion": c.get("bg_motion", "Drift"),
        "stars": int(c.get("space_star_density", 90)),
        "meteors": bool(c.get("space_shooting_stars", True)),
        "orbits": bool(c.get("space_orbit_rings", True)),
    })
    return ('<style>#sky{position:fixed;left:0;top:0;width:100%;height:100%;z-index:-3}</style>'
            f'<canvas id="sky"></canvas><script>(()=>{{const O={options};{SCENE_JS}}})()</script>')


def plain_start_page(c):
    dark = c["theme"] == "Dark"
    bg, field, line, text, muted = (
        ("#232326", "#1c1c1e", "#3e3e43", "#e4e4e6", "#98989e") if dark
        else ("#ffffff", "#ffffff", "#cfcfd4", "#1d1d1f", "#6c6c72")
    )
    hour12 = "true" if c["clock"] == "12-hour" else "false"
    links = re_tiles.sub("", link_tiles(c["links"]))
    scene = c["background"] if c["background"] in SCENES else ""
    space = ""
    if scene:
        bg, field, line, text, muted = "#05060f", "#12152480", "#ffffff26", "#eef0f7", "#aeb3c6"
        space = sky_canvas(c, scene, ["#3b2a86", "#155a7a"])
    action = SEARCH_ENGINES[c["search"]].split("?")[0]
    return f"""<!doctype html><meta charset="utf-8"><title>New tab</title>
<style>
body {{ margin:0; padding:8vh 24px 0; background:{bg}; color:{text};
  font:14px "Segoe UI",system-ui,sans-serif; }}
main {{ max-width:540px; margin:0 auto; }}
p {{ margin:0 0 14px; color:{muted}; text-align:center; }}
#time {{ display:block; color:{text}; font-size:88px; font-weight:300; line-height:1; letter-spacing:-2px; }}
#date {{ display:block; color:{text}; font-size:16px; font-weight:600; margin:10px 0 18px; }}
input {{ width:100%; box-sizing:border-box; height:40px; padding:0 12px; font:inherit;
  color:{text}; background:{field}; border:1px solid {line}; border-radius:6px; outline:0; }}
input:focus {{ border-color:{c["accent"]}; }}
nav {{ display:flex; flex-wrap:wrap; gap:8px 22px; margin-top:18px; }}
nav a {{ color:{muted}; text-decoration:none; }}
nav a:hover {{ color:{text}; text-decoration:underline; }}
[hidden], #time[hidden], #date[hidden] {{ display:none; }}
#sky {{ position:fixed; inset:0; width:100%; height:100%; z-index:-1; }}
</style>
{space}
<main>
<p {"" if c["greeting"] else "hidden"}>{html.escape(c["greeting"])}</p>
<p><span id="time" {"" if c["show_clock"] else "hidden"}></span>
<span id="date" {"" if c["show_date"] else "hidden"}></span></p>
<form action="{action}"><input name="q" placeholder="Search {html.escape(c["search"])}" autocomplete="off" autofocus></form>
<nav>{links}</nav>
</main>
<script>
function tick() {{
  const now = new Date();
  document.getElementById("time").textContent =
    now.toLocaleTimeString("en-GB", {{hour:"2-digit", minute:"2-digit", hour12:{hour12}}});
  document.getElementById("date").textContent =
    now.toLocaleDateString("en-GB", {{weekday:"long", day:"numeric", month:"long"}});
}}
tick();
setInterval(tick, 15000);
</script>"""


re_tiles = _re.compile(r"<b>.*?</b>")


def start_page(c):
    if c["background"] == "Plain" or c["background"] in SCENES:
        return plain_start_page(c)
    if c["background"] in SPACE_THEMES:
        # The space page keeps its own animations and orange, whatever the toolbar uses.
        accent = "#ffad5c" if c["accent"] == DEFAULTS["accent"] else c["accent"]
        c = {**c, "ui_animations": True, "accent": accent}
    dark = c["theme"] == "Dark"
    base, text, glass = (
        ("#1b1e27", "#ffffff", "#ffffff24") if dark
        else ("#dfe3ee", "#1d2030", "#ffffffa0")
    )
    blobs = BACKGROUNDS.get(c["background"], BACKGROUNDS["Aurora"])
    picture = wallpaper_data(c["wallpaper"]) if c["background"] == "My picture" else ""
    background = picture or (
        f"radial-gradient(ellipse at 85% 18%, {blobs[0]} 0, transparent 42%),"
        f"radial-gradient(ellipse at 0% 72%, {blobs[1]} 0, transparent 38%),"
        f"radial-gradient(ellipse at 88% 100%, {blobs[2]} 0, transparent 45%),"
        f"radial-gradient(ellipse at 55% 55%, {blobs[3]} 0, transparent 50%)"
    )
    greeting = html.escape(c["greeting"])
    eclipse = ""
    if not picture and c["background"] not in SPACE_THEMES:
        background = "none"
        eclipse = sky_canvas({**c, "space_shooting_stars": False}, "Clouds", list(blobs))
    corona = html.escape(c.get("space_corona_color") or c.get("accent") or "#ffad5c")
    space_cfg = SPACE_THEMES.get(c["background"])
    if space_cfg is not None:
        base, text, glass = "#05060f", "#ffffff", "#ffffff14"
        default_corona, neb_a, neb_b, space_mode = space_cfg
        background = "none"
        sky = sky_canvas({**c, "space_shooting_stars": False}, "Starfield", [neb_a[:7], neb_b[:7]])
        corona = html.escape(c.get("space_corona_color") or default_corona)
        orbits = '<div class="orbit o1"></div><div class="orbit o2"></div>' if c.get("space_orbit_rings", True) else ""
        shooters = (
            '<div class="shooting-star" style="animation:shootStar 8s linear 1.2s infinite;"></div>'
            '<div class="shooting-star s2" style="animation:shootStar 12s linear 5.5s infinite;"></div>'
            if c.get("space_shooting_stars", True) else ""
        )
        warp_rings = '<div class="warp-ring w1"></div><div class="warp-ring w2"></div>' if space_mode == "warp" else ""
        pulsar_wave = '<div class="pulsar-wave"></div>' if space_mode in ("pulse", "flare") else ""
        eclipse = (
            f'{sky}{orbits}{warp_rings}{pulsar_wave}'
            f'<div id="eclipse" class="mode-{space_mode}" '
            f'style="box-shadow:0 -1px 0 1px #ffe3b8, 0 -3px 22px 2px {corona}cc, 0 0 80px 14px {corona}40;"></div>'
            f'{shooters}'
        )
    hour12 = "true" if c["clock"] == "12-hour" else "false"
    action = SEARCH_ENGINES[c["search"]].split("?")[0]
    brand = json.dumps(c["name"]).replace("<", "\\u003c")
    anim_css = "" if not c.get("ui_animations", True) else """
@keyframes riseIn {
  from { opacity: 0; transform: translateY(14px) scale(0.985); }
  to { opacity: 1; transform: translateY(0) scale(1); }
}
@keyframes pulseGlow { from { opacity: 0; } to { opacity: 1; } }
#eclipse::after { content: ""; position: absolute; inset: 0; border-radius: 50%; will-change: opacity;
  box-shadow: 0 -1px 0 1px #fff1d6, 0 -5px 30px 4px #ffad5cff, 0 0 105px 20px #c4502a66;
  animation: pulseGlow 2.5s ease-in-out infinite alternate; }
.orbit { will-change: transform; }
#hello, #time, #date, form, nav { animation: riseIn .42s cubic-bezier(.22,1,.36,1) both; }
#time { animation-delay: .05s; }
#date { animation-delay: .1s; }
form { animation-delay: .15s; }
nav { animation-delay: .22s; }
nav a:active { transform: translateY(0) scale(0.96); }
"""
    return f"""<!doctype html><meta charset="utf-8"><title>New tab</title>
<style>
body {{ margin:0; height:100vh; overflow:hidden; display:flex; flex-direction:column;
  align-items:center; padding-top:18vh; box-sizing:border-box; color:{text};
  font-family:"Segoe UI",system-ui,sans-serif; background-color:{base};
  background-image:{background}; background-size:cover; background-position:center; }}
nav {{ display:flex; flex-wrap:wrap; justify-content:center; gap:14px; margin-top:32px; }}
nav a {{ display:flex; flex-direction:column; align-items:center; gap:8px; width:96px;
  padding:15px 0; border-radius:14px; background:{glass}; color:{text};
  border:1px solid #ffffff1a; text-decoration:none; font-size:12px;
  transition:transform .24s cubic-bezier(.34,1.56,.64,1), box-shadow .24s ease, border-color .22s ease, background .22s ease; }}
nav a:hover {{ border-color:{c["accent"]}; background:#ffffff26; transform:translateY(-8px) scale(1.06);
  box-shadow:0 12px 28px {c["accent"]}44, 0 0 18px {c["accent"]}33; }}
nav a:active {{ transform:translateY(-2px) scale(0.97); }}
nav b {{ width:36px; height:36px; line-height:36px; text-align:center;
  border-radius:50%; background:{glass}; font-size:15px; font-weight:600; }}
#eclipse {{ position:absolute; top:calc(18vh - 72px); width:300px; height:300px;
  border-radius:50%; background:#05060f; z-index:-1;
  box-shadow:0 -1px 0 1px #ffe3b8, 0 -3px 22px 2px {corona}cc, 0 0 80px 14px {corona}40; }}
.orbit {{ position:fixed; left:50%; top:34%; border-radius:50%; border:1px dashed #ffffff1a;
  transform:translate(-50%,-50%); pointer-events:none; z-index:-2; }}
.orbit.o1 {{ width:540px; height:540px; animation: spinSlow 48s linear infinite; }}
.orbit.o2 {{ width:820px; height:820px; animation: spinSlow 85s linear infinite reverse; }}
@keyframes spinSlow {{ from {{ transform:translate(-50%,-50%) rotate(0deg); }} to {{ transform:translate(-50%,-50%) rotate(360deg); }} }}
@keyframes shootStar {{
  0% {{ transform:translate3d(-12vw,-8vh,0) scale(.4); opacity:0; }}
  12% {{ opacity:.95; }}
  100% {{ transform:translate3d(115vw,58vh,0) scale(1.1); opacity:0; }}
}}
.shooting-star {{ position:fixed; top:12%; left:-10vw; width:140px; height:2px;
  background:linear-gradient(90deg, transparent, #fff, {corona}); border-radius:999px;
  pointer-events:none; z-index:-1; opacity:0; }}
.shooting-star.s2 {{ top:28%; width:95px; opacity:0; }}
.warp-ring {{ position:fixed; left:50%; top:34%; border-radius:50%;
  border:1.5px solid {corona}55; transform:translate(-50%,-50%) scale(.35);
  pointer-events:none; z-index:-2; animation:warpExpand 4.6s ease-out infinite; }}
.warp-ring.w1 {{ width:420px; height:420px; }}
.warp-ring.w2 {{ width:420px; height:420px; animation-delay:2.3s; }}
@keyframes warpExpand {{
  0% {{ transform:translate(-50%,-50%) scale(.3); opacity:.85; }}
  100% {{ transform:translate(-50%,-50%) scale(2.4); opacity:0; }}
}}
.pulsar-wave {{ position:fixed; left:50%; top:calc(18vh + 78px); width:300px; height:300px;
  border-radius:50%; border:2px solid {corona}88; transform:translate(-50%,-50%) scale(1);
  pointer-events:none; z-index:-2; animation:pulsarPing 2.8s ease-out infinite; }}
@keyframes pulsarPing {{
  0% {{ transform:translate(-50%,-50%) scale(1); opacity:.85; }}
  100% {{ transform:translate(-50%,-50%) scale(2.25); opacity:0; }}
}}
#eclipse.mode-flare {{ animation: flarePulse 3.2s ease-in-out infinite; }}
@keyframes flarePulse {{
  0%, 100% {{ transform:scale(1); filter:brightness(1); }}
  50% {{ transform:scale(1.05); filter:brightness(1.35); }}
}}
#hello {{ height:30px; font-size:22px; margin-bottom:12px; }}
#time {{ font-size:88px; font-weight:300; line-height:1; letter-spacing:-2px; }}
[hidden] {{ display:none; }}
#date {{ font-size:16px; font-weight:600; margin:10px 0 32px; }}
form {{ display:flex; align-items:center; gap:12px; width:min(560px,80vw);
  padding:0 18px; height:50px; border-radius:25px; background:{glass};
  border:1px solid #ffffff2e; box-shadow:0 8px 24px #0005; transition:border-color .18s ease, box-shadow .18s ease; }}
form:focus-within {{ border-color:{c["accent"]}; box-shadow:0 0 0 3px {c["accent"]}33, 0 8px 24px #0006; }}
input {{ flex:1; border:0; outline:0; background:transparent; color:{text}; font-size:16px; }}
input::placeholder {{ color:{text}; opacity:.65; }}
footer {{ position:fixed; right:16px; bottom:10px; font-size:12px; opacity:.6; }}
{anim_css}
</style>
{eclipse}
<div id="hello">{greeting}</div>
<div id="time" {"" if c["show_clock"] else "hidden"}></div>
<div id="date" {"" if c["show_date"] else "hidden"}></div>
<form action="{action}">
  <input name="q" placeholder="Search the web" autocomplete="off" autofocus>
</form>
<nav>{link_tiles(c["links"])}</nav>
<footer id="brand"></footer>
<script>
document.getElementById("brand").textContent = {brand};
function tick() {{
  if (document.hidden) return;
  const now = new Date();
  document.getElementById("time").textContent =
    now.toLocaleTimeString("en-GB", {{hour:"2-digit", minute:"2-digit", hour12:{hour12}}});
  document.getElementById("date").textContent =
    now.toLocaleDateString("en-GB", {{weekday:"long", day:"numeric", month:"long"}});
}}
tick();
setInterval(tick, 15000);
</script>"""


def is_start(url):
    return url.scheme() in ("data", "about") or url.host() == START_HOST



class BookmarkDialog(QDialog):
    """Dialog to add or edit a bookmark, folder, or javascript: bookmarklet."""

    def __init__(self, parent=None, title="", url="", folder="", folders=None, custom_icon="", mode="Add bookmark"):
        super().__init__(parent)
        self.setWindowTitle(mode)
        self.setMinimumWidth(460)
        layout = QFormLayout(self)
        self.title_edit = QLineEdit(title)
        self.icon_combo = QComboBox()
        self.icon_combo.setEditable(True)
        for preset in ("", "⭐", "🔥", "⚡", "🎮", "🛠️", "📚", "🎵", "🎥", "💻", "🌙", "🧪"):
            self.icon_combo.addItem(preset)
        self.icon_combo.setCurrentText(custom_icon or "")
        self.folder_combo = QComboBox()
        self.folder_combo.setEditable(True)
        folder_list = sorted({f for f in (folders or []) if f})
        self.folder_combo.addItem("")
        for f in folder_list:
            self.folder_combo.addItem(f)
        self.folder_combo.setCurrentText(folder or "")
        self.url_edit = QPlainTextEdit(url)
        self.url_edit.setPlaceholderText("https://example.com  OR  javascript:alert('Hello!')")
        self.url_edit.setMinimumHeight(90)
        layout.addRow("Name:", self.title_edit)
        layout.addRow("Custom icon:", self.icon_combo)
        layout.addRow("Folder:", self.folder_combo)
        layout.addRow("URL or script:", self.url_edit)
        hint = QLabel("Leave Folder empty for top-level, or type a new folder name. Start with javascript: for bookmarklets.")
        hint.setWordWrap(True)
        hint.setStyleSheet("opacity: 0.7; font-size: 11px;")
        layout.addRow(hint)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def values(self):
        return (
            self.title_edit.text().strip(),
            self.url_edit.toPlainText().strip(),
            self.folder_combo.currentText().strip(),
            self.icon_combo.currentText().strip(),
        )


AD_HOSTS = frozenset("""
doubleclick.net googlesyndication.com googleadservices.com google-analytics.com googletagservices.com
adservice.google.com amazon-adsystem.com adnxs.com rubiconproject.com pubmatic.com openx.net
criteo.com criteo.net taboola.com outbrain.com scorecardresearch.com quantserve.com moatads.com
adsrvr.org casalemedia.com smartadserver.com ads-twitter.com hotjar.com 3lift.com bidswitch.net
sharethrough.com indexww.com adform.net teads.tv
""".split())


def is_ad_host(host):
    parts = host.lower().split(".")
    return any(".".join(parts[i:]) in AD_HOSTS for i in range(len(parts) - 1))


class AdBlocker(QWebEngineUrlRequestInterceptor):
    """Drops requests to well-known ad and tracker servers, which is most of what slows pages down."""

    def __init__(self, browser, parent):
        super().__init__(parent)
        self.browser = browser

    def interceptRequest(self, info):
        if not self.browser.settings.get("adblock", True):
            return
        if info.resourceType() == QWebEngineUrlRequestInfo.ResourceType.ResourceTypeMainFrame:
            return  # a link you click yourself always opens
        if is_ad_host(info.requestUrl().host()):
            info.block(True)


class QuietPage(QWebEnginePage):
    def javaScriptConsoleMessage(self, level, message, lineNumber, sourceID):
        # Websites' own errors stay out of your terminal (F12 still shows them).
        # Set ECLIPSE_SHOW_CONSOLE=1 to print them again.
        ours = sourceID.startswith(("data:", "about:")) or not sourceID
        if _NOISE_PATTERNS.search(message) or not (ours or _os.environ.get("ECLIPSE_SHOW_CONSOLE")):
            return
        super().javaScriptConsoleMessage(level, message, lineNumber, sourceID)


class Pagina(QWebEngineView):
    def __init__(self, browser):
        super().__init__()
        self.browser = browser
        self.is_start_page = False
        self.suspended = False
        self.setPage(QuietPage(browser.profile, self))
        self.page().fullScreenRequested.connect(browser.web_fullscreen)
        self.page().recentlyAudibleChanged.connect(lambda _=False, p=self: browser.update_media_controls())

    def contextMenuEvent(self, event):
        request = self.lastContextMenuRequest()
        if request is None:
            return
        menu = self.build_context_menu(request)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        menu.popup(event.globalPos())

    def build_context_menu(self, request):
        """A right-click menu laid out like Chrome's, depending on what was clicked."""
        browser, page = self.browser, self.page()
        web = QWebEnginePage.WebAction
        menu = QMenu(self)

        def item(label, function, enabled=True):
            menu.addAction(label, function).setEnabled(enabled)

        def do(label, action):
            item(label, lambda: page.triggerAction(action), page.action(action).isEnabled())

        link, media = request.linkUrl(), request.mediaUrl()
        selected = request.selectedText().strip()
        image = request.mediaType() == request.MediaType.MediaTypeImage
        editable = request.isContentEditable()

        if not link.isEmpty() and link.scheme() != "javascript":
            def open_in_background():
                current = browser.tabs.currentIndex()
                browser.nieuw_tabblad(link)
                browser.tabs.setCurrentIndex(current)
            item("Open link in new tab", open_in_background)
            do("Save link as...", web.DownloadLinkToDisk)
            do("Copy link address", web.CopyLinkToClipboard)
            menu.addSeparator()
        if image:
            item("Open image in new tab", lambda: browser.nieuw_tabblad(media))
            do("Save image as...", web.DownloadImageToDisk)
            do("Copy image", web.CopyImageToClipboard)
            do("Copy image address", web.CopyImageUrlToClipboard)
            menu.addSeparator()
        if editable:
            do("Undo\tCtrl+Z", web.Undo)
            do("Redo\tCtrl+Y", web.Redo)
            menu.addSeparator()
            do("Cut\tCtrl+X", web.Cut)
            do("Copy\tCtrl+C", web.Copy)
            do("Paste\tCtrl+V", web.Paste)
            do("Paste as plain text", web.PasteAndMatchStyle)
            do("Select all\tCtrl+A", web.SelectAll)
            menu.addSeparator()
        elif selected:
            do("Copy\tCtrl+C", web.Copy)
            engine = browser.settings["search"]
            short = (selected[:30] + "...") if len(selected) > 30 else selected
            short = " ".join(short.split()).replace("&", "&&")
            item(f'Search {engine} for "{short}"',
                 lambda: browser.nieuw_tabblad(QUrl(SEARCH_ENGINES[engine] + quote_plus(selected))))
            menu.addSeparator()
        if link.isEmpty() and not image and not editable and not selected:
            history = page.history()
            item("Back\tAlt+Left", self.back, history.canGoBack())
            item("Forward\tAlt+Right", self.forward, history.canGoForward())
            item("Reload\tF5", browser.reload_page)
            menu.addSeparator()
            item("Bookmark this page\tCtrl+D", browser.bewaar_bladwijzer)
            do("Save as...\tCtrl+S", web.SavePage)
            item("Print to PDF...\tCtrl+P", browser.save_pdf)
            do("Select all\tCtrl+A", web.SelectAll)
            menu.addSeparator()
            if browser.can_edit(self):
                menu.addMenu(browser.tools_menu)
            do("View page source", web.ViewSource)
        item("Inspect\tF12", lambda: browser.inspect(page))
        return menu

    def createWindow(self, _type):
        return self.browser.nieuw_tabblad(load=False)


class SettingsTab(QWidget):
    """Sleek sidebar-driven, glassmorphic Settings dashboard with live search and hover cards."""

    def __init__(self, browser, current):
        super().__init__()
        self.browser = browser
        self.accent = current["accent"]
        self.bg_tint = current.get("bg_tint", "")
        self.wallpaper = current["wallpaper"]
        self.space_corona_color = current.get("space_corona_color", "#ffad5c")
        self.checks = {}
        self._row_widgets = []  # (label_text, card_widget) for live filtering

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # --- Left Navigation Sidebar ---
        nav = QWidget()
        nav.setObjectName("settingsNav")
        nav.setFixedWidth(220)
        nav_layout = QVBoxLayout(nav)
        nav_layout.setContentsMargins(14, 18, 14, 18)
        nav_layout.setSpacing(6)

        title = QLabel("Settings")
        title.setObjectName("settingsTitle")
        nav_layout.addWidget(title)

        self.search_box = QLineEdit()
        self.search_box.setObjectName("settingsSearch")
        self.search_box.setPlaceholderText("Search settings...")
        self.search_box.setClearButtonEnabled(True)
        self.search_box.textChanged.connect(self._filter_settings)
        nav_layout.addWidget(self.search_box)

        nav_layout.addSpacing(8)
        self._nav_buttons = []
        self._pages = []

        from PyQt6.QtWidgets import QStackedWidget
        self.stack = QStackedWidget()

        sections = [
            "General",
            "Appearance",
            "Sidebar",
            "Tabs",
            "Motion and media",
            "Space backgrounds",
            "Privacy",
        ]
        for idx, label in enumerate(sections):
            btn = QPushButton(label)
            btn.setObjectName("settingsNavBtn")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, i=idx: self._switch_section(i))
            nav_layout.addWidget(btn)
            self._nav_buttons.append(btn)

        nav_layout.addStretch()

        save_btn = QPushButton("Save")
        save_btn.setObjectName("settingsSaveBtn")
        save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        save_btn.clicked.connect(self.save)
        nav_layout.addWidget(save_btn)

        reset_btn = QPushButton("Reset defaults")
        reset_btn.setObjectName("settingsGhostBtn")
        reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        reset_btn.clicked.connect(self.reset_defaults)
        nav_layout.addWidget(reset_btn)

        close_btn = QPushButton("Close tab")
        close_btn.setObjectName("settingsGhostBtn")
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(lambda: self.browser.close_settings_tab(self))
        nav_layout.addWidget(close_btn)

        root.addWidget(nav)
        root.addWidget(self.stack, 1)

        # --- Build Pages ---
        gen_lay = self._make_page("General", "Core browser behavior, toolbar layout, and bookmarks.")
        self.name = QLineEdit(current["name"])
        self.home = QLineEdit(current["home"])
        self.search = QComboBox()
        self.search.addItems(SEARCH_ENGINES)
        self.search.setCurrentText(current["search"])
        self.toolbar = QComboBox()
        self.toolbar.addItems(["Top", "Bottom"])
        self.toolbar.setCurrentText(current["toolbar"])
        self.zoom = QDoubleSpinBox(minimum=0.5, maximum=3.0, singleStep=0.1)
        self.zoom.setValue(current["zoom"])
        self.font_size = QSpinBox(minimum=10, maximum=20)
        self.font_size.setValue(int(current.get("font_size", 13)))
        self.show_home = self._chk("show_home", current["show_home"])
        self.show_status_bar = self._chk("show_status_bar", current.get("show_status_bar", True))
        self.compact_toolbar = self._chk("compact_toolbar", current.get("compact_toolbar", False))
        self.restore = self._chk("restore", current.get("restore", False))
        self.bookmarks_bar = self._chk("bookmarks_bar", current.get("bookmarks_bar", True))
        self.bookmarks_show_icons = self._chk("bookmarks_show_icons", current.get("bookmarks_show_icons", True))
        self.allow_bookmarklets = self._chk("allow_bookmarklets", current.get("allow_bookmarklets", True))
        self.gemini_auto_capture = self._chk("gemini_auto_capture", current.get("gemini_auto_capture", False))

        for lbl, w in (
            ("Browser name", self.name),
            ("Homepage", self.home),
            ("Search engine", self.search),
            ("Toolbar position", self.toolbar),
            ("Page zoom", self.zoom),
            ("UI font size (px)", self.font_size),
            ("Show home button", self.show_home),
            ("Show status bar", self.show_status_bar),
            ("Compact toolbar", self.compact_toolbar),
            ("Reopen tabs at start", self.restore),
            ("Show bookmarks bar", self.bookmarks_bar),
            ("Show bookmark icons", self.bookmarks_show_icons),
            ("Allow javascript: bookmarklets", self.allow_bookmarklets),
            ("Auto-copy screenshot on Gemini open", self.gemini_auto_capture),
        ):
            self._add_card(gen_lay, lbl, w)
        gen_lay.addStretch()

        app_lay = self._make_page("Appearance", "Theme, accent glow, backgrounds, and custom CSS.")
        self.theme = QComboBox()
        self.theme.addItems(["Dark", "Light"])
        self.theme.setCurrentText(current["theme"])

        color_row = QHBoxLayout()
        self.color_btn = QPushButton(self.accent)
        self.color_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.color_btn.clicked.connect(self.pick_color)
        color_row.addWidget(self.color_btn)
        color_wrap = QWidget()
        color_wrap.setLayout(color_row)

        self.background = QComboBox()
        self.background.addItems([*BACKGROUNDS, "My picture"])
        self.background.setCurrentText(current["background"])

        self.bg_motion = QComboBox()
        self.bg_motion.addItems(["Drift", "Parallax", "Static"])
        self.bg_motion.setCurrentText(current.get("bg_motion", "Drift"))

        tint_row = QHBoxLayout()
        self.tint_btn = QPushButton(self.bg_tint or "None")
        self.tint_btn.clicked.connect(self.pick_tint)
        clear_tint = QPushButton("Clear")
        clear_tint.clicked.connect(self.clear_tint)
        tint_row.addWidget(self.tint_btn)
        tint_row.addWidget(clear_tint)
        tint_wrap = QWidget()
        tint_wrap.setLayout(tint_row)

        self.bg_blur = QSlider(Qt.Orientation.Horizontal)
        self.bg_blur.setRange(0, 28)
        self.bg_blur.setValue(int(current.get("bg_blur", 0)))

        self.bg_dim = QSlider(Qt.Orientation.Horizontal)
        self.bg_dim.setRange(0, 80)
        self.bg_dim.setValue(int(current.get("bg_dim", 0)))

        self.bg_glow_intensity = QSlider(Qt.Orientation.Horizontal)
        self.bg_glow_intensity.setRange(20, 200)
        self.bg_glow_intensity.setValue(int(current.get("bg_glow_intensity", 100)))

        pic_row = QHBoxLayout()
        pic_btn = QPushButton("Choose picture...")
        pic_btn.clicked.connect(self.pick_picture)
        self.pic_label = QLabel(Path(self.wallpaper).name if self.wallpaper else "None")
        pic_row.addWidget(pic_btn)
        pic_row.addWidget(self.pic_label, 1)
        pic_wrap = QWidget()
        pic_wrap.setLayout(pic_row)

        self.greeting = QLineEdit(current["greeting"])
        self.greeting.setPlaceholderText("Welcome back!")
        self.clock = QComboBox()
        self.clock.addItems(["24-hour", "12-hour"])
        self.clock.setCurrentText(current["clock"])
        self.show_clock = self._chk("show_clock", current.get("show_clock", True))
        self.show_date = self._chk("show_date", current.get("show_date", True))
        self.bg_vignette = self._chk("bg_vignette", current.get("bg_vignette", True))
        self.links = QPlainTextEdit(current["links"])
        self.links.setMaximumHeight(90)
        self.custom_css = QPlainTextEdit(current.get("custom_css", ""))
        self.custom_css.setPlaceholderText("/* Optional extra Qt stylesheet CSS */")
        self.custom_css.setMaximumHeight(90)

        for lbl, w in (
            ("Theme", self.theme),
            ("Accent color", color_wrap),
            ("Background", self.background),
            ("Background motion", self.bg_motion),
            ("Background tint", tint_wrap),
            ("Background blur", self.bg_blur),
            ("Background dim", self.bg_dim),
            ("Eclipse glow intensity", self.bg_glow_intensity),
            ("Own picture", pic_wrap),
            ("Background vignette", self.bg_vignette),
            ("Greeting", self.greeting),
            ("Clock format", self.clock),
            ("Show clock", self.show_clock),
            ("Show date", self.show_date),
            ("Quick links (Name | address)", self.links),
            ("Custom UI CSS", self.custom_css),
        ):
            self._add_card(app_lay, lbl, w)
        app_lay.addStretch()

        side_lay = self._make_page("Sidebar", "Position, size, style, and which buttons appear on the side rail.")
        self.side_visible = self._chk("side_visible", current.get("side_visible", True))
        self.side_position = QComboBox()
        self.side_position.addItems(["Left", "Right"])
        self.side_position.setCurrentText(current.get("side_position", "Left"))
        self.side_width = QSpinBox(minimum=44, maximum=96)
        self.side_width.setValue(int(current.get("side_width", 56)))
        self.side_icon_size = QSpinBox(minimum=14, maximum=30)
        self.side_icon_size.setValue(int(current.get("side_icon_size", 20)))
        self.side_style = QComboBox()
        self.side_style.addItems(["Solid", "Transparent", "Accent Border"])
        self.side_style.setCurrentText(current.get("side_style", "Solid"))
        self.side_show_logo = self._chk("side_show_logo", current.get("side_show_logo", True))
        self.side_show_new_tab = self._chk("side_show_new_tab", current.get("side_show_new_tab", True))
        self.side_show_ai = self._chk("side_show_ai", current.get("side_show_ai", True))
        self.side_show_bookmarks = self._chk("side_show_bookmarks", current.get("side_show_bookmarks", True))
        self.side_show_downloads = self._chk("side_show_downloads", current.get("side_show_downloads", True))
        self.side_show_tabs = self._chk("side_show_tabs", current.get("side_show_tabs", True))
        self.side_show_notes = self._chk("side_show_notes", current.get("side_show_notes", True))
        self.side_show_history = self._chk("side_show_history", current.get("side_show_history", True))
        self.side_show_screenshot = self._chk("side_show_screenshot", current.get("side_show_screenshot", True))
        self.side_show_tools = self._chk("side_show_tools", current.get("side_show_tools", True))
        self.side_show_fullscreen = self._chk("side_show_fullscreen", current.get("side_show_fullscreen", True))
        for lbl, w in (
            ("Show sidebar", self.side_visible),
            ("Sidebar position", self.side_position),
            ("Sidebar width (px)", self.side_width),
            ("Sidebar icon size (px)", self.side_icon_size),
            ("Sidebar style", self.side_style),
            ("Show logo badge", self.side_show_logo),
            ("Show New Tab button", self.side_show_new_tab),
            ("Show AI Sidebar button", self.side_show_ai),
            ("Show Bookmarks button", self.side_show_bookmarks),
            ("Show Downloads button", self.side_show_downloads),
            ("Show Tabs Switcher button", self.side_show_tabs),
            ("Show Quick Notes button", self.side_show_notes),
            ("Show History button", self.side_show_history),
            ("Show Screenshot button", self.side_show_screenshot),
            ("Show Page tools button", self.side_show_tools),
            ("Show Fullscreen button", self.side_show_fullscreen),
        ):
            self._add_card(side_lay, lbl, w)
        side_lay.addStretch()

        tab_lay = self._make_page("Tabs", "Tab sizing, corner radius, switch animations, and suspension.")
        self.tab_min_width = QSpinBox(minimum=70, maximum=260)
        self.tab_min_width.setValue(int(current.get("tab_min_width", 130)))
        self.tab_radius = QSpinBox(minimum=0, maximum=18)
        self.tab_radius.setValue(int(current.get("tab_radius", 8)))
        self.tab_close_mode = QComboBox()
        self.tab_close_mode.addItems(["Hover", "Always", "Never"])
        self.tab_close_mode.setCurrentText(current.get("tab_close_mode", "Hover"))
        self.tab_underline_style = QComboBox()
        self.tab_underline_style.addItems(["Accent", "Glow", "Pill"])
        self.tab_underline_style.setCurrentText(current.get("tab_underline_style", "Accent"))
        self.tab_switch_anim = QComboBox()
        self.tab_switch_anim.addItems(["Fade", "Slide", "None"])
        self.tab_switch_anim.setCurrentText(current.get("tab_switch_anim", "Fade"))
        self.tab_compact = self._chk("tab_compact", current.get("tab_compact", False))
        self.tab_show_index = self._chk("tab_show_index", current.get("tab_show_index", False))
        self.auto_suspend_tabs = self._chk("auto_suspend_tabs", current.get("auto_suspend_tabs", False))

        for lbl, w in (
            ("Tab min width (px)", self.tab_min_width),
            ("Tab corner radius (px)", self.tab_radius),
            ("Tab close button", self.tab_close_mode),
            ("Active tab style", self.tab_underline_style),
            ("Tab switch animation", self.tab_switch_anim),
            ("Compact tabs", self.tab_compact),
            ("Show tab numbers", self.tab_show_index),
            ("Auto-suspend inactive tabs", self.auto_suspend_tabs),
        ):
            self._add_card(tab_lay, lbl, w)
        tab_lay.addStretch()

        anim_lay = self._make_page("Motion and media", "Motion speed, hover glow, and equalizer bars.")
        self.anim_speed = QComboBox()
        self.anim_speed.addItems(["Snappy", "Normal", "Smooth"])
        self.anim_speed.setCurrentText(current.get("anim_speed", "Normal"))
        self.ui_animations = self._chk("ui_animations", current.get("ui_animations", True))
        self.hover_lift = self._chk("hover_lift", current.get("hover_lift", True))
        self.button_ripple_glow = self._chk("button_ripple_glow", current.get("button_ripple_glow", True))
        self.dock_slide_anim = self._chk("dock_slide_anim", current.get("dock_slide_anim", True))
        self.always_show_media = self._chk("always_show_media", current.get("always_show_media", False))
        self.media_eq_anim = self._chk("media_eq_anim", current.get("media_eq_anim", True))

        for lbl, w in (
            ("Animation speed", self.anim_speed),
            ("Enable UI animations", self.ui_animations),
            ("Hover lift & pop effects", self.hover_lift),
            ("Button accent glow on hover", self.button_ripple_glow),
            ("Dock & sidebar slide animations", self.dock_slide_anim),
            ("Always show media button", self.always_show_media),
            ("Animated equalizer bars", self.media_eq_anim),
        ):
            self._add_card(anim_lay, lbl, w)
        anim_lay.addStretch()

        space_lay = self._make_page("Space backgrounds", "Starfield density, corona glow, shooting stars, and orbital rings.")
        self.space_star_density = QSlider(Qt.Orientation.Horizontal)
        self.space_star_density.setRange(40, 420)
        self.space_star_density.setValue(int(current.get("space_star_density", 180)))
        self.space_corona_btn = QPushButton(self.space_corona_color)
        self.space_corona_btn.clicked.connect(self.pick_corona)
        self.tile_hover_style = QComboBox()
        self.tile_hover_style.addItems(["Lift + Glow", "Tilt Scale", "Neon Border"])
        self.tile_hover_style.setCurrentText(current.get("tile_hover_style", "Lift + Glow"))
        self.space_shooting_stars = self._chk("space_shooting_stars", current.get("space_shooting_stars", True))
        self.space_orbit_rings = self._chk("space_orbit_rings", current.get("space_orbit_rings", True))
        self.search_focus_pulse = self._chk("search_focus_pulse", current.get("search_focus_pulse", True))

        for lbl, w in (
            ("Starfield density", self.space_star_density),
            ("Eclipse corona color", self.space_corona_btn),
            ("Quick-link hover style", self.tile_hover_style),
            ("Shooting stars", self.space_shooting_stars),
            ("Orbital rings", self.space_orbit_rings),
            ("Search bar focus pulse", self.search_focus_pulse),
        ):
            self._add_card(space_lay, lbl, w)
        space_lay.addStretch()

        priv_lay = self._make_page("Privacy", "Ad blocking, dark mode injection, and session privacy.")
        self.adblock = self._chk("adblock", current.get("adblock", True))
        self.dark_sites = self._chk("dark_sites", current.get("dark_sites", False))
        self.do_not_track = self._chk("do_not_track", current.get("do_not_track", True))
        self.block_webrtc_ip = self._chk("block_webrtc_ip", current.get("block_webrtc_ip", False))
        self.clear_on_exit = self._chk("clear_on_exit", current.get("clear_on_exit", False))

        for lbl, w in (
            ("Block common ads", self.adblock),
            ("Dark mode on websites", self.dark_sites),
            ("Send Do Not Track header", self.do_not_track),
            ("Reduce WebRTC local IP leaks", self.block_webrtc_ip),
            ("Clear session file on exit", self.clear_on_exit),
        ):
            self._add_card(priv_lay, lbl, w)
        priv_lay.addStretch()

        self._switch_section(0)

    def _make_page(self, heading, subtitle):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(32, 24, 32, 24)
        layout.setSpacing(0)
        host.setMaximumWidth(760)

        h = QLabel(heading)
        h.setObjectName("settingsPageTitle")
        layout.addWidget(h)
        layout.addSpacing(8)

        scroll.setWidget(host)
        self.stack.addWidget(scroll)
        self._pages.append(scroll)
        return layout

    def _add_card(self, layout, label_text, control):
        card = QWidget()
        card.setObjectName("settingCard")
        card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        row = QHBoxLayout(card)
        row.setContentsMargins(0, 9, 0, 9)
        row.setSpacing(16)
        lbl = QLabel(label_text)
        lbl.setObjectName("settingCardLabel")
        row.addWidget(lbl, 1)
        row.addWidget(control)
        layout.addWidget(card)
        self._row_widgets.append((label_text.lower(), card))

    def _switch_section(self, idx):
        self.stack.setCurrentIndex(idx)
        for i, b in enumerate(self._nav_buttons):
            b.setChecked(i == idx)
        if self.browser.settings.get('ui_animations', False):
            self.browser.animate_fade(self._pages[idx], 0.85, 1.0, 120)

    def _filter_settings(self, query):
        q = query.strip().lower()
        for label_text, card in self._row_widgets:
            card.setVisible(not q or q in label_text)

    def _chk(self, key, val):
        box = QCheckBox()
        box.setChecked(bool(val))
        box.setCursor(Qt.CursorShape.PointingHandCursor)
        self.checks[key] = box
        return box

    def pick_picture(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose a background", "", "Images (*.png *.jpg *.jpeg *.bmp *.webp)"
        )
        if path:
            self.wallpaper = path
            self.pic_label.setText(Path(path).name)
            self.background.setCurrentText("My picture")

    def pick_color(self):
        color = QColorDialog.getColor(parent=self)
        if color.isValid():
            self.accent = color.name()
            self.color_btn.setText(self.accent)

    def pick_tint(self):
        color = QColorDialog.getColor(parent=self)
        if color.isValid():
            self.bg_tint = color.name()
            self.tint_btn.setText(self.bg_tint)

    def pick_corona(self):
        color = QColorDialog.getColor(parent=self)
        if color.isValid():
            self.space_corona_color = color.name()
            self.space_corona_btn.setText(self.space_corona_color)

    def clear_tint(self):
        self.bg_tint = ""
        self.tint_btn.setText("None")

    def reset_defaults(self):
        self.browser.apply_settings_tab_values(dict(DEFAULTS))
        self.browser.close_settings_tab(self)
        self.browser.open_settings()

    def save(self):
        values = {
            "name": self.name.text().strip() or DEFAULTS["name"],
            "home": self.home.text().strip() or DEFAULTS["home"],
            "search": self.search.currentText(),
            "theme": self.theme.currentText(),
            "accent": self.accent,
            "toolbar": self.toolbar.currentText(),
            "anim_speed": self.anim_speed.currentText(),
            "zoom": round(self.zoom.value(), 1),
            "font_size": self.font_size.value(),
            "side_position": self.side_position.currentText(),
            "side_width": self.side_width.value(),
            "side_icon_size": self.side_icon_size.value(),
            "side_style": self.side_style.currentText(),
            "tab_min_width": self.tab_min_width.value(),
            "tab_radius": self.tab_radius.value(),
            "tab_close_mode": self.tab_close_mode.currentText(),
            "tab_underline_style": self.tab_underline_style.currentText(),
            "tab_switch_anim": self.tab_switch_anim.currentText(),
            "greeting": self.greeting.text().strip(),
            "clock": self.clock.currentText(),
            "background": self.background.currentText(),
            "bg_motion": self.bg_motion.currentText(),
            "bg_tint": self.bg_tint,
            "bg_blur": self.bg_blur.value(),
            "bg_dim": self.bg_dim.value(),
            "bg_glow_intensity": self.bg_glow_intensity.value(),
            "space_star_density": self.space_star_density.value(),
            "space_corona_color": self.space_corona_color,
            "tile_hover_style": self.tile_hover_style.currentText(),
            "wallpaper": self.wallpaper,
            "links": self.links.toPlainText(),
            "custom_css": self.custom_css.toPlainText(),
            **{key: box.isChecked() for key, box in self.checks.items()},
        }
        self.browser.apply_settings_tab_values(values)


def extension_sidebar_url(info):
    """Best-effort resolution of an extension's sidebar / side-panel URL."""
    for attr in ("sidePanelUrl", "sidebarUrl"):
        fn = getattr(info, attr, None)
        if callable(fn):
            url = fn()
            if isinstance(url, QUrl) and not url.isEmpty():
                return url
    path_str = ""
    for install_attr in ("installPath", "path"):
        fn = getattr(info, install_attr, None)
        if callable(fn):
            val = fn()
            if val:
                path_str = str(val)
                break
    ext_id = ""
    for id_attr in ("id", "extensionId"):
        fn = getattr(info, id_attr, None)
        if callable(fn):
            val = fn()
            if val:
                ext_id = str(val)
                break
    if path_str:
        manifest_path = Path(path_str) / "manifest.json"
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            manifest = {}
        rel = ""
        side_panel = manifest.get("side_panel")
        if isinstance(side_panel, dict):
            rel = side_panel.get("default_path") or ""
        if not rel:
            sidebar_action = manifest.get("sidebar_action")
            if isinstance(sidebar_action, dict):
                rel = sidebar_action.get("default_panel") or ""
        if rel:
            rel = rel.lstrip("/")
            if ext_id:
                return QUrl(f"chrome-extension://{ext_id}/{rel}")
            candidate = Path(path_str) / rel
            if candidate.exists():
                return QUrl.fromLocalFile(str(candidate))
    return QUrl()


class ExtensionSidebarDock(QDockWidget):
    """Dockable sidebar host for a loaded browser extension."""

    def __init__(self, browser, info, url):
        super().__init__(f"{info.name()} Sidebar", browser)
        self.browser = browser
        self.info = info
        self.url = url
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setMinimumWidth(360)

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        bar = QHBoxLayout()
        title = QLabel(info.name())
        title.setStyleSheet("font-weight: 600;")
        bar.addWidget(title, 1)

        reload_btn = QToolButton(toolTip="Reload sidebar")
        reload_btn.setIcon(icon("reload", browser.icon_color()))
        reload_btn.clicked.connect(lambda _=False: self.view.setUrl(self.url))
        bar.addWidget(reload_btn)

        pop_btn = QToolButton(toolTip="Open in popup window")
        pop_btn.setIcon(icon("pip", browser.icon_color()))
        pop_btn.clicked.connect(lambda _=False: browser.open_popup(info))
        bar.addWidget(pop_btn)

        layout.addLayout(bar)

        self.view = QWebEngineView(container)
        self.view.setPage(QuietPage(browser.profile, self.view))
        self.view.setUrl(url)
        layout.addWidget(self.view, 1)

        self.setWidget(container)
        self.visibilityChanged.connect(self._on_vis)

    def _on_vis(self, visible):
        if visible:
            self.browser.animate_slide_in(self, offset_x=24, offset_y=0, duration=220)


class GeminiSidebar(QWidget):
    PROVIDERS = {
        "Gemini": "https://gemini.google.com/app",
        "ChatGPT": "https://chatgpt.com",
    }

    def __init__(self, browser):
        super().__init__()
        self.browser = browser
        self._loaded = False
        self._split_loaded = False
        self._provider = "Gemini"
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        self.header = QWidget()
        header = self.header
        header.setObjectName("aiHeader")
        h_layout = QVBoxLayout(header)
        h_layout.setContentsMargins(8, 6, 8, 6)
        h_layout.setSpacing(5)

        top_row = QHBoxLayout()
        top_row.setSpacing(4)
        self.provider_box = QComboBox()
        self.provider_box.setMinimumWidth(78)
        self.provider_box.addItems(["Gemini", "ChatGPT", "Split View"])
        self.provider_box.currentTextChanged.connect(self._switch_mode)
        top_row.addWidget(self.provider_box)

        self.dock_width_box = QComboBox()
        self.dock_width_box.setMinimumWidth(64)
        self.dock_width_box.setToolTip("Resize AI sidebar window width")
        self.dock_width_box.addItems(["160px", "200px", "260px", "320px", "420px", "540px"])
        self.dock_width_box.setCurrentText("320px")
        self.dock_width_box.currentTextChanged.connect(self._apply_dock_width)
        top_row.addWidget(self.dock_width_box)

        self.scale_box = QComboBox()
        self.scale_box.setMinimumWidth(58)
        self.scale_box.setToolTip("Zoom AI page content")
        self.scale_box.addItems(["100%", "90%", "80%", "70%", "60%"])
        self.scale_box.currentTextChanged.connect(self._apply_zoom)
        top_row.addWidget(self.scale_box)

        close_btn = QPushButton("×")
        close_btn.setToolTip("Close AI sidebar")
        close_btn.setFixedWidth(28)
        close_btn.setObjectName("aiClose")
        close_btn.clicked.connect(self.close_sidebar)
        top_row.addWidget(close_btn)
        h_layout.addLayout(top_row)

        action_row = QHBoxLayout()
        action_row.setSpacing(4)
        for label, icon_name, fn in (
            ("Capture", "camera", self.copy_screenshot),
            ("Reload", "reload", self.reload_gemini),
        ):
            btn = QPushButton(label)
            btn.setMinimumWidth(0)
            browser.set_icon(btn, icon_name)
            btn.clicked.connect(lambda _=False, f=fn: f())
            action_row.addWidget(btn)

        tab_btn = QPushButton("Tab")
        tab_btn.setMinimumWidth(0)
        tab_btn.setToolTip("Open current AI provider in a full tab (easier for Google sign-in)")
        tab_btn.clicked.connect(self.open_in_tab)
        action_row.addWidget(tab_btn)
        h_layout.addLayout(action_row)

        chip_row = QHBoxLayout()
        chip_row.setSpacing(4)
        for label, prompt in (
            ("Summarize", "Summarize this page clearly with key points."),
            ("Explain", "Explain the main idea of this page simply."),
            ("Quiz me", "Create 5 short practice questions from this page."),
        ):
            chip = QPushButton(label)
            chip.setObjectName("aiChip")
            chip.clicked.connect(lambda _=False, p=prompt: self.send_quick_prompt(p))
            chip_row.addWidget(chip)
        h_layout.addLayout(chip_row)
        layout.addWidget(header)

        from PyQt6.QtWidgets import QSplitter
        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.view = Pagina(browser)
        self.split_view = Pagina(browser)
        self.split_view.hide()
        self.splitter.addWidget(self.view)
        self.splitter.addWidget(self.split_view)
        layout.addWidget(self.splitter, 1)

        self._install_esc_handlers()

    def _install_esc_handlers(self):
        targets = [
            self, self.header, self.splitter,
            self.view, self.split_view,
            self.provider_box, self.dock_width_box, self.scale_box,
        ]
        for w in targets:
            w.installEventFilter(self)
        self._hook_web_view_esc(self.view)
        self._hook_web_view_esc(self.split_view)
        for view in (self.view, self.split_view):
            view.loadFinished.connect(lambda _ok=False, v=view: self._hook_web_view_esc(v))
        self._esc_hook_timer = QTimer(self)
        self._esc_hook_timer.setInterval(1200)
        self._esc_hook_timer.timeout.connect(self._refresh_web_esc_hooks)
        self._esc_hook_timer.start()

    def _hook_web_view_esc(self, view):
        if view is None:
            return
        if view.focusProxy() is not None:
            view.focusProxy().installEventFilter(self)
        for child in view.findChildren(QWidget):
            child.installEventFilter(self)

    def _refresh_web_esc_hooks(self):
        if not self.browser.dock.isVisible():
            return
        self._hook_web_view_esc(self.view)
        if self.split_view.isVisible():
            self._hook_web_view_esc(self.split_view)

    def _is_inside_ai_sidebar(self, obj):
        dock = getattr(self.browser, "dock", None)
        if dock is None or not dock.isVisible():
            return False
        fw = QApplication.focusWidget()
        for candidate in (obj, fw):
            if candidate is None:
                continue
            if candidate is dock or candidate is self or dock.isAncestorOf(candidate) or self.isAncestorOf(candidate):
                return True
        return False

    def eventFilter(self, obj, event):
        if event.type() == event.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            if self._is_inside_ai_sidebar(obj):
                self.close_sidebar()
                return True
        return super().eventFilter(obj, event)

    def ensure_loaded(self):
        if not self._loaded:
            self._loaded = True
            self.view.setUrl(QUrl(self.PROVIDERS[self._provider]))

    def _switch_mode(self, mode):
        self._loaded = True
        if mode == "Split View":
            self.view.setUrl(QUrl(self.PROVIDERS["Gemini"]))
            if not self._split_loaded:
                self._split_loaded = True
                self.split_view.setUrl(QUrl(self.PROVIDERS["ChatGPT"]))
            self.split_view.show()
        else:
            self._provider = mode
            self.split_view.hide()
            self.view.setUrl(QUrl(self.PROVIDERS[mode]))

    def _apply_zoom(self, text):
        factor = int(text.rstrip("%")) / 100.0
        self.view.setZoomFactor(factor)
        if self.split_view.isVisible():
            self.split_view.setZoomFactor(factor)

    def _apply_dock_width(self, text):
        try:
            target = max(140, int(text.rstrip("px")))
        except ValueError:
            return
        dock = self.browser.dock
        dock.setMinimumWidth(140)
        self.setMinimumWidth(140)
        self.view.setMinimumWidth(140)
        self.split_view.setMinimumWidth(140)

        if dock.isFloating():
            dock.resize(target, dock.height())
            return

        start = max(140, dock.width() or target)
        if start == target or not self.browser.settings.get("ui_animations", True):
            self._set_dock_width_immediate(target)
            return

        timer = getattr(self, "_dock_slide_timer", None)
        if timer is not None and timer.isActive():
            timer.stop()

        duration_ms = max(120, self.browser.anim_duration(220))
        steps = max(8, duration_ms // 16)
        self._dock_slide_step = 0
        self._dock_slide_steps = steps
        self._dock_slide_start = start
        self._dock_slide_target = target

        def _tick():
            self._dock_slide_step += 1
            t = min(1.0, self._dock_slide_step / self._dock_slide_steps)
            eased = 1.0 - ((1.0 - t) ** 3)
            cur = int(round(self._dock_slide_start + (self._dock_slide_target - self._dock_slide_start) * eased))
            self._set_dock_width_immediate(cur)
            if t >= 1.0:
                self._dock_slide_timer.stop()

        self._dock_slide_timer = QTimer(self)
        self._dock_slide_timer.setInterval(16)
        self._dock_slide_timer.timeout.connect(_tick)
        self._dock_slide_timer.start()

    def _set_dock_width_immediate(self, width):
        dock = self.browser.dock
        prev_max = dock.maximumWidth()
        dock.setMinimumWidth(width)
        dock.setMaximumWidth(width)
        self.browser.resizeDocks([dock], [width], Qt.Orientation.Horizontal)
        QApplication.processEvents()
        dock.setMinimumWidth(140)
        dock.setMaximumWidth(prev_max)
    def reload_gemini(self):
        self._loaded = True
        self.view.reload()
        if self.split_view.isVisible():
            self.split_view.reload()

    def open_in_tab(self):
        url = self.view.url()
        if url.isEmpty():
            url = QUrl(self.PROVIDERS[self._provider])
        self.browser.nieuw_tabblad(url)

    def close_sidebar(self):
        self.browser.dock.hide()

    def send_quick_prompt(self, prompt):
        self.ensure_loaded()
        QApplication.clipboard().setText(prompt)
        self.view.setFocus()
        self.browser.statusBar().showMessage(
            "Prompt copied — paste with Ctrl+V in the AI sidebar", 6000
        )

    def copy_screenshot(self):
        current = self.browser.huidige()
        if current:
            QApplication.clipboard().setPixmap(current.grab())
        self.view.setFocus()
        self.browser.statusBar().showMessage(
            "Screenshot copied — paste with Ctrl+V in the AI sidebar", 8000
        )

    def save_screenshot(self):
        current = self.browser.huidige()
        if not current:
            return
        image = current.grab()
        path, _ = QFileDialog.getSaveFileName(
            self, "Save screenshot", str(Path.home() / "screenshot.png"), "PNG (*.png)"
        )
        if path:
            image.save(path, "PNG")



class EqualizerBars(QWidget):
    """Animated equalizer bars that react to playback state."""

    def __init__(self, accent_color, parent=None):
        super().__init__(parent)
        self.accent = QColor(accent_color)
        self.active = False
        self.setFixedSize(28, 16)
        self._heights = [4, 10, 7, 13]
        self._timer = QTimer(self)
        self._timer.setInterval(130)
        self._timer.timeout.connect(self._tick)

    def set_active(self, active):
        self.active = active
        if active and not self._timer.isActive():
            self._timer.start()
        elif not active:
            self._timer.stop()
            self._heights = [3, 3, 3, 3]
            self.update()

    def _tick(self):
        self._heights = [random.randint(3, 15) for _ in range(4)]
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = 4
        gap = 3
        for i, h in enumerate(self._heights):
            x = i * (w + gap)
            y = self.height() - h
            p.setBrush(self.accent if self.active else QColor(128, 132, 150, 140))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(x, y, w, h, 2, 2)
        p.end()


class MediaDeckCard(QWidget):
    """Rich media controller card for a tab with video/audio elements."""

    def __init__(self, browser, tab_index, page):
        super().__init__()
        self.browser = browser
        self.tab_index = tab_index
        self.page = page
        self.setMinimumWidth(315)
        self._seeking = False
        self._loop = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        header = QHBoxLayout()
        self.eq = EqualizerBars(browser.settings["accent"], self)
        self.eq.setVisible(bool(browser.settings.get("media_eq_anim", True)))
        header.addWidget(self.eq)
        self.title_lbl = QLabel((page.title() or "Playing tab")[:32])
        self.title_lbl.setStyleSheet("font-weight: 600;")
        header.addWidget(self.title_lbl, 1)
        jump_btn = QPushButton("Tab")
        jump_btn.setFixedHeight(24)
        jump_btn.clicked.connect(self._jump_tab)
        header.addWidget(jump_btn)
        layout.addLayout(header)

        seek_row = QHBoxLayout()
        self.cur_lbl = QLabel("0:00")
        self.cur_lbl.setStyleSheet("font-size: 11px; opacity: 0.75;")
        self.seek_slider = QSlider(Qt.Orientation.Horizontal)
        self.seek_slider.setRange(0, 1000)
        self.seek_slider.sliderPressed.connect(lambda: setattr(self, "_seeking", True))
        self.seek_slider.sliderReleased.connect(self._commit_seek)
        self.dur_lbl = QLabel("0:00")
        self.dur_lbl.setStyleSheet("font-size: 11px; opacity: 0.75;")
        seek_row.addWidget(self.cur_lbl)
        seek_row.addWidget(self.seek_slider, 1)
        seek_row.addWidget(self.dur_lbl)
        layout.addLayout(seek_row)

        controls = QHBoxLayout()
        controls.setSpacing(4)
        color = browser.icon_color()

        back_btn = QToolButton(toolTip="-10s")
        back_btn.setIcon(icon("prev", color))
        back_btn.clicked.connect(lambda _=False: self._run_js("m.currentTime = Math.max(0, m.currentTime - 10);"))
        controls.addWidget(back_btn)

        self.play_btn = QToolButton(toolTip="Play / Pause")
        self.play_btn.setIcon(icon("pause", color))
        self.play_btn.clicked.connect(self._toggle_play)
        controls.addWidget(self.play_btn)

        fwd_btn = QToolButton(toolTip="+10s")
        fwd_btn.setIcon(icon("next", color))
        fwd_btn.clicked.connect(lambda _=False: self._run_js("m.currentTime = Math.min(m.duration || m.currentTime + 10, m.currentTime + 10);"))
        controls.addWidget(fwd_btn)

        muted = page.page().isAudioMuted()
        self.mute_btn = QToolButton(toolTip="Unmute" if muted else "Mute")
        self.mute_btn.setIcon(icon("mute" if muted else "unmute", color))
        self.mute_btn.clicked.connect(self._toggle_mute)
        controls.addWidget(self.mute_btn)

        self.loop_btn = QToolButton(toolTip="Loop media", checkable=True)
        self.loop_btn.setIcon(icon("loop", color))
        self.loop_btn.clicked.connect(self._toggle_loop)
        controls.addWidget(self.loop_btn)

        controls.addStretch()
        self.speed_box = QComboBox()
        self.speed_box.addItems(["0.75x", "1x", "1.25x", "1.5x", "2x"])
        self.speed_box.setCurrentText("1x")
        self.speed_box.currentTextChanged.connect(self._set_speed)
        controls.addWidget(self.speed_box)
        layout.addLayout(controls)

        vol_row = QHBoxLayout()
        vol_lbl = QLabel("Vol")
        vol_lbl.setStyleSheet("font-size: 11px; opacity: 0.75;")
        self.vol_slider = QSlider(Qt.Orientation.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(100)
        self.vol_slider.valueChanged.connect(self._set_volume)
        self.vol_val = QLabel("100%")
        self.vol_val.setStyleSheet("font-size: 11px; opacity: 0.75;")
        vol_row.addWidget(vol_lbl)
        vol_row.addWidget(self.vol_slider, 1)
        vol_row.addWidget(self.vol_val)
        layout.addLayout(vol_row)

        self.refresh_state()

    def _jump_tab(self):
        self.browser.tabs.setCurrentIndex(self.tab_index)
        self.browser.media_menu.close()

    def _run_js(self, body):
        js = f"""
        (function(){{
          const media = Array.from(document.querySelectorAll('video, audio'));
          const m = media.find(x => !x.paused && !x.ended) || media[0];
          if (!m) return;
          {body}
        }})();
        """
        self.page.page().runJavaScript(js)

    def _toggle_play(self):
        self._run_js("if (m.paused) m.play(); else m.pause();")
        QTimer.singleShot(150, self.refresh_state)

    def _toggle_mute(self):
        p = self.page.page()
        p.setAudioMuted(not p.isAudioMuted())
        self.refresh_state()

    def _toggle_loop(self):
        self._loop = self.loop_btn.isChecked()
        self._run_js(f"m.loop = {'true' if self._loop else 'false'};")
        color = self.browser.settings["accent"] if self._loop else self.browser.icon_color()
        self.loop_btn.setIcon(icon("loop", color))

    def _set_speed(self, text):
        rate = float(text.rstrip("x"))
        self._run_js(f"m.playbackRate = {rate};")

    def _set_volume(self, value):
        self.vol_val.setText(f"{value}%")
        self._run_js(f"m.volume = {value / 100.0};")

    def _commit_seek(self):
        ratio = self.seek_slider.value() / 1000.0
        self._run_js(f"if (isFinite(m.duration) && m.duration > 0) m.currentTime = m.duration * {ratio};")
        self._seeking = False

    @staticmethod
    def _fmt(sec):
        if not sec or sec < 0:
            return "0:00"
        s = int(sec)
        return f"{s // 60}:{s % 60:02d}"

    def refresh_state(self):
        js = """
        (function(){
          const media = Array.from(document.querySelectorAll('video, audio'));
          const m = media.find(x => !x.paused && !x.ended) || media[0];
          if (!m) return null;
          return {
            paused: m.paused,
            loop: Boolean(m.loop),
            cur: m.currentTime || 0,
            dur: isFinite(m.duration) ? m.duration : 0,
            vol: Math.round((m.volume ?? 1) * 100),
            rate: m.playbackRate || 1
          };
        })();
        """
        def apply(state):
            if not state:
                return
            color = self.browser.icon_color()
            paused = bool(state["paused"])
            self.eq.set_active(not paused and self.browser.settings.get("ui_animations", True))
            self.play_btn.setIcon(icon("play" if paused else "pause", color))
            self._loop = bool(state.get("loop", False))
            self.loop_btn.setChecked(self._loop)
            self.loop_btn.setIcon(icon("loop", self.browser.settings["accent"] if self._loop else color))
            muted = self.page.page().isAudioMuted()
            self.mute_btn.setIcon(icon("mute" if muted else "unmute", color))
            cur = float(state["cur"])
            dur = float(state["dur"])
            self.cur_lbl.setText(self._fmt(cur))
            self.dur_lbl.setText(self._fmt(dur))
            if not self._seeking and dur > 0:
                self.seek_slider.setValue(int(min(1000, max(0, (cur / dur) * 1000))))
            if not self.vol_slider.isSliderDown():
                vol = int(state["vol"])
                self.vol_slider.blockSignals(True)
                self.vol_slider.setValue(vol)
                self.vol_slider.blockSignals(False)
                self.vol_val.setText(f"{vol}%")
        self.page.page().runJavaScript(js, apply)


class SideRail(QToolBar):
    """Sidebar that shrinks its buttons to fit, so none drop off when the media button appears."""

    def __init__(self):
        super().__init__(movable=False)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit()

    def actionEvent(self, event):
        super().actionEvent(event)
        QTimer.singleShot(0, self.fit)

    def fit(self):
        buttons, fixed = [], 0
        for action in self.actions():
            widget = self.widgetForAction(action)
            if not action.isVisible() or widget is None:
                continue
            if isinstance(widget, QToolButton):
                buttons.append(widget)
            else:  # logo and separator; the spacer can shrink to nothing
                fixed += widget.minimumSizeHint().height() if widget.objectName() == "sideLogo" else 2
        if not buttons:
            return
        # 24px covers the rail's own padding and the gaps around the fixed items.
        slot = (self.height() - fixed - 24) // len(buttons)
        spacing = 6 if slot >= 46 else 2
        size = max(22, min(44, slot - spacing))
        self.layout().setSpacing(spacing)
        icon_px = max(14, min(self.iconSize().width(), size - 8))
        for button in buttons:
            button.setFixedHeight(size)
            button.setIconSize(QSize(icon_px, icon_px))


class TabBar(QTabBar):
    """Hand-painted tabs: favicon, left-aligned title, loading spinner, widths that shrink to fit."""

    def __init__(self):
        super().__init__(documentMode=True, tabsClosable=True, movable=True)
        self.colors = {"strip": "#18181a", "active": "#28282b", "hover": "#222225",
                       "text": "#ececee", "muted": "#9b9ba2", "line": "#38383c", "accent": "#5b8fd6"}
        self.max_width = 220
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self._hover = -1
        self._angle = 0
        self._spin = QTimer(self)
        self._spin.setInterval(40)
        self._spin.timeout.connect(self._turn)

    def tabSizeHint(self, index):
        room = self.parentWidget().width() - 56 if self.parentWidget() else 800
        width = max(40, min(self.max_width, room // max(1, self.count())))
        return QSize(width, 34)

    def minimumTabSizeHint(self, index):
        return self.tabSizeHint(index)

    close_mode = "Always"

    def sync_close_buttons(self):
        # Narrow tabs keep only the active one's close button, so icons stay clickable.
        for i in range(self.count()):
            button = self.tabButton(i, QTabBar.ButtonPosition.RightSide) or self.tabButton(i, QTabBar.ButtonPosition.LeftSide)
            if button is not None:
                wide = self.tabRect(i).width() >= 90
                button.setVisible(self.close_mode != "Never" and (wide or i == self.currentIndex()))

    def tabLayoutChange(self):
        super().tabLayoutChange()
        self.sync_close_buttons()

    def reflow(self):
        self.setElideMode(self.elideMode())  # makes Qt ask for tab sizes again

    def start_spinner(self):
        self._spin.start()

    def _page(self, index):
        widget = self.parent_tabs.widget(index)
        return widget if isinstance(widget, Pagina) else None

    def _turn(self):
        self._angle = (self._angle + 18) % 360
        if not any(getattr(self._page(i), "loading", False) for i in range(self.count())):
            self._spin.stop()
        self.update()

    def mouseMoveEvent(self, event):
        hover = self.tabAt(event.position().toPoint())
        if hover != self._hover:
            self._hover = hover
            self.update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        index = self.tabAt(event.position().toPoint())
        if event.button() == Qt.MouseButton.MiddleButton and index >= 0:
            self.tabCloseRequested.emit(index)
            return
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event):
        self._hover = -1
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, _event):
        c = self.colors
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        current = self.currentIndex()
        for i in range(self.count()):
            r = self.tabRect(i)
            selected, hovered = i == current, i == self._hover
            p.setPen(Qt.PenStyle.NoPen)
            if selected:
                p.setBrush(QColor(c["active"]))
                p.drawRoundedRect(r.adjusted(1, 0, -1, 8), 8, 8)
            elif hovered:
                p.setBrush(QColor(c["hover"]))
                p.drawRoundedRect(r.adjusted(2, 3, -2, -4), 6, 6)
            elif i + 1 != current and i + 1 != self._hover:
                p.fillRect(r.right(), r.top() + 9, 1, r.height() - 18, QColor(c["line"]))

            narrow = r.width() < 70
            if narrow and selected and self.close_mode != "Never":
                continue  # the close button takes the whole tab
            box = QRect(r.center().x() - 7 if narrow else r.left() + 11, r.center().y() - 7, 15, 15)
            page = self._page(i)
            if page is not None and getattr(page, "loading", False):
                p.setPen(QPen(QColor(c["accent"]), 2))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawArc(box.adjusted(2, 2, -2, -2), -self._angle * 16, 260 * 16)
            elif page is None:
                icon("settings", c["muted"]).paint(p, box)
            elif not page.is_start_page and not page.icon().isNull():
                page.icon().paint(p, box)
            else:
                make_moon_icon("#ffad5c", c["active"] if selected else c["strip"]).paint(p, box)

            if narrow:
                continue
            has_close = self.close_mode != "Never" and (r.width() >= 90 or selected)
            text = r.adjusted(34, 0, -28 if has_close else -8, 0)
            p.setPen(QColor(c["text"] if selected else c["muted"]))
            p.drawText(text, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                       p.fontMetrics().elidedText(self.tabText(i), Qt.TextElideMode.ElideRight, text.width()))
        p.end()


class AddressBar(QLineEdit):
    """Address field with the loading progress drawn along its bottom edge."""

    progress = 0
    accent = "#5b8fd6"

    def set_progress(self, value):
        self.progress = value if 0 < value < 100 else 0
        self.update()

    def focusInEvent(self, event):
        super().focusInEvent(event)
        if event.reason() == Qt.FocusReason.MouseFocusReason:
            QTimer.singleShot(0, self.selectAll)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.progress:
            p = QPainter(self)
            p.fillRect(8, self.height() - 3, (self.width() - 16) * self.progress // 100, 2,
                       QColor(self.accent))
            p.end()


class BrowserTabs(QWidget):
    """Tab strip above the toolbars, like a normal browser. Mimics the parts of QTabWidget used here."""

    currentChanged = pyqtSignal(int)
    tabCloseRequested = pyqtSignal(int)

    def __init__(self):
        super().__init__()
        self._bar = TabBar()
        self._bar.parent_tabs = self
        self._bar.setObjectName("tabs")
        self._bar.setExpanding(False)
        self._bar.setDrawBase(False)
        self._bar.setElideMode(Qt.TextElideMode.ElideRight)
        self.stack = QStackedWidget()

        self.strip = QWidget()
        self.strip.setObjectName("tabStrip")
        self.strip.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self._strip_layout = QHBoxLayout(self.strip)
        self._strip_layout.setContentsMargins(8, 6, 8, 0)
        self._strip_layout.setSpacing(4)
        self._strip_layout.addWidget(self._bar)
        self._strip_layout.addStretch(1)

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)
        self._layout.addWidget(self.strip)
        self._row = QHBoxLayout()
        self._row.setSpacing(0)
        self._row.addWidget(self.stack, 1)
        self._layout.addLayout(self._row, 1)

        self._bar.currentChanged.connect(self._changed)
        self._bar.tabMoved.connect(self._moved)
        self._bar.tabCloseRequested.connect(self.tabCloseRequested)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._bar.reflow()

    def set_toolbars(self, toolbar, bookmarks):
        self._toolbar = toolbar
        self._layout.insertWidget(1, toolbar)
        self._layout.insertWidget(2, bookmarks)

    def set_side_bar(self, side, position):
        side.setOrientation(Qt.Orientation.Vertical)
        self._row.removeWidget(side)
        if position == "Right":
            self._row.addWidget(side)
        else:
            self._row.insertWidget(0, side)

    def set_toolbar_position(self, position):
        self._layout.removeWidget(self._toolbar)
        if position == "Bottom":
            self._layout.addWidget(self._toolbar)
        else:
            self._layout.insertWidget(1, self._toolbar)

    def setCornerWidget(self, widget, *_):
        self._strip_layout.insertWidget(1, widget)

    def _changed(self, index):
        self.stack.setCurrentIndex(index)
        self._bar.sync_close_buttons()
        self.currentChanged.emit(index)

    def _moved(self, source, target):
        widget = self.stack.widget(source)
        self.stack.removeWidget(widget)
        self.stack.insertWidget(target, widget)
        self.stack.setCurrentIndex(self._bar.currentIndex())

    def addTab(self, widget, title):
        self.stack.addWidget(widget)
        return self._bar.addTab(title)

    def removeTab(self, index):
        self._bar.blockSignals(True)
        self.stack.removeWidget(self.stack.widget(index))
        self._bar.removeTab(index)
        self._bar.blockSignals(False)
        self._changed(self._bar.currentIndex())

    def tabBar(self):
        return self._bar

    def count(self):
        return self._bar.count()

    def widget(self, index):
        return self.stack.widget(index)

    def indexOf(self, widget):
        return self.stack.indexOf(widget)

    def currentIndex(self):
        return self._bar.currentIndex()

    def currentWidget(self):
        return self.stack.currentWidget()

    def setCurrentIndex(self, index):
        self._bar.setCurrentIndex(index)

    def tabText(self, index):
        return self._bar.tabText(index)

    def setTabText(self, index, text):
        self._bar.setTabText(index, text)

    def setTabToolTip(self, index, text):
        self._bar.setTabToolTip(index, text)


class Browser(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = load_settings()
        self._last_style_key = None
        self._animations = []
        self.resize(1200, 800)
        self.bladwijzers = self.laad_bladwijzers()
        self.folder_colors = self.load_folder_colors()
        self.downloads = []

        self.profile = self._make_profile()
        self.blocker = AdBlocker(self, self.profile)
        self.profile.setUrlRequestInterceptor(self.blocker)
        self.profile.downloadRequested.connect(self.download)
        self.closed_tabs = []
        self.icons = []

        web = self.profile.settings()
        for name in ("PluginsEnabled", "PdfViewerEnabled", "FullScreenSupportEnabled", "DnsPrefetchEnabled", "LocalStorageEnabled"):
            attr = getattr(QWebEngineSettings.WebAttribute, name, None)
            if attr is not None:
                web.setAttribute(attr, True)

        self.tabs = BrowserTabs()
        self.tabs.tabCloseRequested.connect(self.sluit_tabblad)
        self.tabs.currentChanged.connect(self.werk_bij)
        self.tabs.tabBar().setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tabs.tabBar().customContextMenuRequested.connect(self.tab_context_menu)
        self.setCentralWidget(self.tabs)

        balk = QToolBar(movable=False)
        self.knop(balk, "back", "Back", "Alt+Left", lambda: self.huidige_page() and self.huidige_page().back())
        self.knop(balk, "forward", "Forward", "Alt+Right", lambda: self.huidige_page() and self.huidige_page().forward())
        self.knop(balk, "reload", "Reload", "F5", self.reload_page)
        self.knop(balk, "home", "Home", "Alt+Home", lambda: self.go_home(self.huidige_page()))
        self.home_action = balk.actions()[-1]
        self.toolbar = balk

        self.adres = AddressBar(placeholderText="Search or enter address")
        search_icon = self.adres.addAction(
            icon("search", self.icon_color()), QLineEdit.ActionPosition.LeadingPosition
        )
        self.icons.append((search_icon, "search"))
        self.address_icon = search_icon
        self.back_action, self.forward_action = balk.actions()[0], balk.actions()[1]
        balk.setIconSize(QSize(18, 18))
        self.adres.returnPressed.connect(self.navigate_from_bar)
        balk.addWidget(self.adres)

        self.knop(balk, "bookmark", "Bookmark this page", "Ctrl+D", self.bewaar_bladwijzer)
        self.menu = QMenu("Bookmarks", self)
        self.main_menu = QMenu(self)
        self.main_menu.addMenu(self.menu)

        self.bar = QToolBar(movable=False)
        self.bar.setObjectName("bookmarks")
        self.bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.bar.customContextMenuRequested.connect(self.bar_context_menu)
        self.bar.setIconSize(QSize(14, 14))
        self.tabs.set_toolbars(balk, self.bar)
        self.vul_menu()

        self.main_menu.addAction("Add bookmark / script...", self.add_custom_bookmark)
        self.main_menu.addAction("Show / hide bookmarks bar  (Ctrl+Shift+B)", self.toggle_bar)
        self.sneltoets("Ctrl+Shift+B", self.toggle_bar)
        self.sneltoets("Ctrl+T", lambda: self.nieuw_tabblad())
        plus = QToolButton(toolTip="New tab (Ctrl+T)")
        self.set_icon(plus, "plus")
        plus.clicked.connect(lambda _=False: self.nieuw_tabblad())
        self.tabs.setCornerWidget(plus, Qt.Corner.TopRightCorner)

        self.sneltoets("Ctrl+W", lambda: self.sluit_tabblad(self.tabs.currentIndex()))
        self.sneltoets("Ctrl+L", lambda: (self.adres.setFocus(), self.adres.selectAll()))
        self.sneltoets("Ctrl+K", self.open_command_palette)

        self.extensions = getattr(self.profile, "extensionManager", lambda: None)()
        self.ext_menu = self.main_menu.addMenu("Extensions")
        self.ext_menu.aboutToShow.connect(self.fill_extensions)
        if self.extensions is not None:
            self.extensions.installFinished.connect(self.extension_added)
            self.extensions.loadFinished.connect(self.extension_added)
            QTimer.singleShot(1500, self.enable_extensions)

        self.extension_sidebars = {}
        self.sidebar = GeminiSidebar(self)
        self.dock = QDockWidget("Gemini", self)
        self.dock.setWidget(self.sidebar)
        self.sidebar.setMinimumWidth(140)
        self.sidebar.view.setMinimumWidth(140)
        self.sidebar.split_view.setMinimumWidth(140)
        self.dock.setMinimumWidth(140)
        self.dock.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self.dock.visibilityChanged.connect(self._on_dock_visibility)
        self.dock.installEventFilter(self)
        self._dock_esc_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Escape), self.dock)
        self._dock_esc_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._dock_esc_shortcut.activated.connect(self.sidebar.close_sidebar)
        app_inst = QApplication.instance()
        if app_inst is not None:
            app_inst.installEventFilter(self)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.dock)
        self.dock.hide()

        side = SideRail()
        side.setObjectName("side")
        side.setIconSize(QSize(int(self.settings.get("side_icon_size", 20)), int(self.settings.get("side_icon_size", 20))))
        side.setFixedWidth(int(self.settings.get("side_width", 56)))
        self.side_bar = side
        self.tabs.set_side_bar(side, self.settings.get("side_position"))

        # Eclipse crescent moon icon at the top of the sidebar
        logo = QLabel()
        logo.setObjectName("sideLogo")
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setToolTip(self.settings["name"])
        logo.setPixmap(make_moon_pixmap(28, logo_color(self.settings), "#1b1d27"))
        self.side_logo_label = logo
        self.side_logo_action = side.addWidget(logo)

        def _rail_sep():
            sep = QWidget()
            sep.setObjectName("sideSep")
            sep.setFixedHeight(1)
            return side.addWidget(sep)

        self.side_sep_action = _rail_sep()

        # New tab quick button
        new_tab_btn = QToolButton(toolTip="New tab (Ctrl+T)")
        new_tab_btn.setObjectName("sideBtn")
        self.set_icon(new_tab_btn, "plus")
        new_tab_btn.clicked.connect(lambda _=False: self.nieuw_tabblad())
        self.side_new_tab_action = side.addWidget(new_tab_btn)

        # Gemini AI button (checkable so it glows while sidebar is open)
        self.gemini_btn = QToolButton(toolTip="AI Sidebar (Ctrl+G)")
        self.gemini_btn.setObjectName("sideBtn")
        self.gemini_btn.setCheckable(True)
        self.set_icon(self.gemini_btn, "assistant")
        self.gemini_btn.clicked.connect(lambda _=False: self.toggle_gemini())
        self.side_ai_action = side.addWidget(self.gemini_btn)
        self.sneltoets("Ctrl+G", self.toggle_gemini)

        stars = QToolButton(toolTip="Bookmarks")
        stars.setObjectName("sideBtn")
        self.set_icon(stars, "bookmarks")
        stars.setMenu(self.menu)
        stars.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.side_bookmarks_action = side.addWidget(stars)

        dl_btn = QToolButton(toolTip="Downloads (Ctrl+J)")
        dl_btn.setObjectName("sideBtn")
        self.set_icon(dl_btn, "save")
        dl_btn.clicked.connect(lambda _=False: self.show_downloads())
        self.side_downloads_action = side.addWidget(dl_btn)

        # Open tabs switcher menu
        self.tabs_menu = QMenu(self)
        self.tabs_menu.aboutToShow.connect(self.populate_tabs_menu)
        tabs_btn = QToolButton(toolTip="Open Tabs Switcher")
        tabs_btn.setObjectName("sideBtn")
        self.set_icon(tabs_btn, "tabs")
        tabs_btn.setMenu(self.tabs_menu)
        tabs_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.side_tabs_action = side.addWidget(tabs_btn)

        # History & Recently closed menu
        self.history_menu = QMenu(self)
        self.history_menu.aboutToShow.connect(self.populate_history_menu)
        hist_btn = QToolButton(toolTip="History & Closed Tabs")
        hist_btn.setObjectName("sideBtn")
        self.set_icon(hist_btn, "history")
        hist_btn.setMenu(self.history_menu)
        hist_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.side_history_action = side.addWidget(hist_btn)

        # Scratchpad / Quick Notes dock toggle
        self.notes_btn = QToolButton(toolTip="Quick Notes (Ctrl+Shift+N)")
        self.notes_btn.setObjectName("sideBtn")
        self.notes_btn.setCheckable(True)
        self.set_icon(self.notes_btn, "notes")
        self.notes_btn.clicked.connect(lambda _=False: self.toggle_notes())
        self.side_notes_action = side.addWidget(self.notes_btn)
        self.sneltoets("Ctrl+Shift+N", self.toggle_notes)

        # Instant screenshot button
        shot_btn = QToolButton(toolTip="Capture Screenshot to Clipboard")
        shot_btn.setObjectName("sideBtn")
        self.set_icon(shot_btn, "camera")
        shot_btn.clicked.connect(lambda _=False: self.sidebar.copy_screenshot())
        self.side_screenshot_action = side.addWidget(shot_btn)

        # Page tools (fun page editing)
        self.tools_menu = QMenu("Page tools", self)
        self.tools_menu.addAction("Edit text on page (on / off)", self.edit_page_text)
        self.tools_menu.addAction("Change all text...", self.change_all_text)
        self.tools_menu.addAction("Change all images...", self.change_all_images)
        self.tools_menu.addSeparator()
        self.tools_menu.addAction("Undo everything (reload page)", self.reload_page)

        def refresh_tools():
            allowed = self.can_edit(self.huidige_page())
            for action in self.tools_menu.actions():
                action.setEnabled(allowed)

        self.tools_menu.aboutToShow.connect(refresh_tools)
        self.tools_menu.aboutToHide.connect(
            lambda: QTimer.singleShot(0, lambda: [a.setEnabled(True) for a in self.tools_menu.actions()]))
        tools_btn = QToolButton(toolTip="Page tools")
        tools_btn.setObjectName("sideBtn")
        self.set_icon(tools_btn, "edit")
        tools_btn.setMenu(self.tools_menu)
        tools_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.side_tools_action = side.addWidget(tools_btn)

        # Fullscreen toggle
        fs_btn = QToolButton(toolTip="Toggle Fullscreen (F11)")
        fs_btn.setObjectName("sideBtn")
        self.set_icon(fs_btn, "fullscreen")
        fs_btn.clicked.connect(lambda _=False: self.toggle_fullscreen())
        self.side_fullscreen_action = side.addWidget(fs_btn)

        self.media_menu = QMenu(self)
        self.media_btn = QToolButton(toolTip="Media controller")
        self.media_btn.setObjectName("mediaBtn")
        self.set_icon(self.media_btn, "media")
        self.media_btn.setMenu(self.media_menu)
        self.media_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.media_action = side.addWidget(self.media_btn)
        self.media_action.setVisible(False)
        self.media_menu.aboutToShow.connect(self.populate_media_menu)

        self._media_cards = []
        self._media_poll_timer = QTimer(self)
        self._media_poll_timer.setInterval(2000)
        self._media_poll_timer.timeout.connect(self._poll_media_cards)

        self._media_pulse_timer = QTimer(self)
        self._media_pulse_timer.setInterval(1400)
        self._media_pulse_state = False
        self._media_pulse_timer.timeout.connect(self._pulse_media_icon)

        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        spacer.setStyleSheet("")
        side.addWidget(spacer)
        gear = QToolButton(toolTip="Settings (Ctrl+,)")
        gear.setObjectName("sideBtn")
        self.set_icon(gear, "settings")
        gear.clicked.connect(lambda _=False: self.open_settings())
        side.addWidget(gear)

        self.main_menu.addMenu(self.tools_menu)
        self.main_menu.addSeparator()
        self.main_menu.addAction("Settings  (Ctrl+,)", self.open_settings)
        self.sneltoets("Ctrl+,", self.open_settings)
        more = QToolButton(toolTip="Menu")
        self.set_icon(more, "menu")
        more.setMenu(self.main_menu)
        more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        balk.addWidget(more)

        self.sneltoets("Ctrl++", lambda: self.zoom(0.1))
        self.sneltoets("Ctrl+=", lambda: self.zoom(0.1))
        self.sneltoets("Ctrl+-", lambda: self.zoom(-0.1))
        self.sneltoets("Ctrl+0", lambda: self.zoom(0))

        self.find_bar = QToolBar(movable=False)
        self.find_box = QLineEdit(placeholderText="Find on page (Enter = next, Esc = close)")
        self.find_box.textChanged.connect(self._find_current)
        self.find_box.returnPressed.connect(self._find_current)
        self.find_bar.addWidget(self.find_box)
        self.addToolBar(Qt.ToolBarArea.BottomToolBarArea, self.find_bar)
        self.find_bar.hide()

        self.main_menu.addSeparator()
        for label, key, function in (
            ("Find on page", "Ctrl+F", self.show_find),
            ("Reopen closed tab", "Ctrl+Shift+T", self.reopen_tab),
            ("Save page as PDF", "Ctrl+P", self.save_pdf),
            ("Mute / unmute tab", "Ctrl+M", self.toggle_mute),
            ("Full screen", "F11", self.toggle_fullscreen),
        ):
            self.main_menu.addAction(f"{label}  ({key})", function)
            self.sneltoets(key, function)

        escape = QAction(self.find_box)
        escape.setShortcut(QKeySequence("Escape"))
        escape.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
        escape.triggered.connect(self.hide_find)
        self.find_box.addAction(escape)

        self.dev_view = QWebEngineView()
        self.dev_dock = QDockWidget("Inspector", self)
        self.dev_dock.setWidget(self.dev_view)
        self.dev_view.setMinimumHeight(280)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.dev_dock)
        self.dev_dock.hide()

        self.main_menu.addSeparator()
        for label, key, function in (
            ("Inspect element", "F12", self.toggle_inspector),
            ("Downloads", "Ctrl+J", self.show_downloads),
            ("Save page", "Ctrl+S", self.save_page),
        ):
            self.main_menu.addAction(f"{label}  ({key})", function)
            self.sneltoets(key, function)
        self.sneltoets("Ctrl+Shift+I", self.toggle_inspector)

        self.statusBar().messageChanged.connect(lambda _: self._sync_status_bar())

        for action in self.main_menu.actions():
            action.setText(_re.sub(r"\s+\((Ctrl[^)]*|F\d+)\)$", "\t\\1", action.text()))

        self.restore_session()
        self.apply_settings()

    def _make_profile(self):
        """One permanent profile, so the cache and your logins survive a restart."""
        base = data_path("browser", ".eclipse_cache")  # cache, cookies and logins
        base.mkdir(parents=True, exist_ok=True)
        self._lock = QLockFile(str(base / "profile.lock"))
        self._lock.setStaleLockTime(0)
        if not self._lock.tryLock(100):
            # A second copy of the browser must not share the files: it browses in memory only.
            return QWebEngineProfile(QApplication.instance())
        for old in base.glob("*_*"):  # per-run folders left by earlier versions
            if old.is_dir() and old.name.split("_")[0] in ("pid", "cache", "storage"):
                shutil.rmtree(old, ignore_errors=True)
        profile = QWebEngineProfile("eclipse", QApplication.instance())
        profile.setCachePath(str(base / "cache"))
        profile.setPersistentStoragePath(str(base / "profile"))
        profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.DiskHttpCache)
        profile.setHttpCacheMaximumSize(512 * 1024 * 1024)
        return profile

    def tab_context_menu(self, pos):
        bar = self.tabs.tabBar()
        idx = bar.tabAt(pos)
        if idx < 0:
            return
        menu = QMenu(self)
        menu.addAction("Duplicate tab", lambda: self.duplicate_tab(idx))
        menu.addAction("Reload tab", lambda: self.reload_tab_at(idx))
        w = self.tabs.widget(idx)
        if isinstance(w, Pagina):
            muted = w.page().isAudioMuted()
            menu.addAction("Unmute tab" if muted else "Mute tab", lambda: self.toggle_mute_at(idx))
            menu.addAction("Wake tab" if w.suspended else "Suspend tab", lambda: self.suspend_tab_at(idx))
        menu.addSeparator()
        menu.addAction("Close other tabs", lambda: self.close_other_tabs(idx))
        menu.addAction("Close tabs to the right", lambda: self.close_tabs_right(idx))
        menu.addAction("Close tab", lambda: self.sluit_tabblad(idx))
        menu.exec(bar.mapToGlobal(pos))

    def duplicate_tab(self, idx):
        w = self.tabs.widget(idx)
        if isinstance(w, Pagina):
            self.nieuw_tabblad(w.url())

    def reload_tab_at(self, idx):
        w = self.tabs.widget(idx)
        if isinstance(w, Pagina):
            if w.is_start_page or is_start(w.url()):
                self.go_home(w)
            else:
                w.reload()

    def toggle_mute_at(self, idx):
        w = self.tabs.widget(idx)
        if isinstance(w, Pagina):
            w.page().setAudioMuted(not w.page().isAudioMuted())

    def suspend_tab_at(self, idx):
        w = self.tabs.widget(idx)
        if not isinstance(w, Pagina):
            return
        if not w.suspended:
            w.suspended = True
            w.setHtml(
                "<body style='background:#0b0c12;color:#b8bdd4;display:flex;align-items:center;"
                "justify-content:center;height:100vh;font-family:sans-serif;'>"
                "<div>Tab suspended to save memory. Click Reload or context menu to wake.</div></body>",
                QUrl("about:blank"),
            )
        else:
            w.suspended = False
            self.go_home(w)

    def close_other_tabs(self, keep_idx):
        for i in range(self.tabs.count() - 1, -1, -1):
            if i != keep_idx:
                self.sluit_tabblad(i)

    def close_tabs_right(self, keep_idx):
        for i in range(self.tabs.count() - 1, keep_idx, -1):
            self.sluit_tabblad(i)

    def refresh_tab_labels(self):
        show_idx = bool(self.settings.get("tab_show_index", False))
        for i in range(self.tabs.count()):
            w = self.tabs.widget(i)
            raw = getattr(w, "_raw_title", None) or self.tabs.tabText(i).lstrip("0123456789. ")
            label = f"{i + 1}. {raw}" if show_idx else raw
            self.tabs.setTabText(i, label[:28])

    def anim_duration(self, base_ms):
        if not self.settings.get("ui_animations", False):
            return 0
        speed = self.settings.get("anim_speed", "Normal")
        factor = {"Snappy": 0.65, "Normal": 1.0, "Smooth": 1.55}.get(speed, 1.0)
        return max(60, int(base_ms * factor))

    def animate_fade(self, widget, start=0.0, end=1.0, duration=180):
        if isinstance(widget, QWebEngineView) or widget.findChild(QWebEngineView) is not None:
            return  # animating a web view can freeze it at the wrong size
        if len(self._animations) >= 2:
            return
        dur = self.anim_duration(duration)
        if dur <= 0:
            return
        effect = widget.graphicsEffect()
        if not isinstance(effect, QGraphicsOpacityEffect):
            effect = QGraphicsOpacityEffect(widget)
            widget.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity", self)
        anim.setDuration(dur)
        anim.setStartValue(start)
        anim.setEndValue(end)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animations.append(anim)
        anim.finished.connect(lambda a=anim, w=widget: self._cleanup_anim(a, w))
        anim.start()

    def animate_slide_in(self, widget, offset_x=0, offset_y=16, duration=220):
        if isinstance(widget, QWebEngineView) or widget.findChild(QWebEngineView) is not None:
            return  # animating a web view can freeze it at the wrong size
        dur = self.anim_duration(duration)
        if dur <= 0:
            return
        effect = widget.graphicsEffect()
        if not isinstance(effect, QGraphicsOpacityEffect):
            effect = QGraphicsOpacityEffect(widget)
            widget.setGraphicsEffect(effect)
        opacity_anim = QPropertyAnimation(effect, b"opacity", self)
        opacity_anim.setDuration(dur)
        opacity_anim.setStartValue(0.15)
        opacity_anim.setEndValue(1.0)
        opacity_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        rect = widget.geometry()
        geom_anim = None
        if rect.width() > 0 and rect.height() > 0:
            start_rect = QRect(rect.x() + offset_x, rect.y() + offset_y, rect.width(), rect.height())
            geom_anim = QPropertyAnimation(widget, b"geometry", self)
            geom_anim.setDuration(dur)
            geom_anim.setStartValue(start_rect)
            geom_anim.setEndValue(rect)
            geom_anim.setEasingCurve(QEasingCurve.Type.OutQuart)

        group = QParallelAnimationGroup(self)
        group.addAnimation(opacity_anim)
        if geom_anim is not None:
            group.addAnimation(geom_anim)
        self._animations.append(group)
        group.finished.connect(lambda g=group, w=widget: self._cleanup_anim(g, w))
        group.start()

    def _cleanup_anim(self, anim, widget=None):
        if anim in self._animations:
            self._animations.remove(anim)
        if widget is not None and not isinstance(widget, (QWebEngineView, Pagina)):
            # Only clear opacity effect on dock/container widgets when done so WebEngine stays crisp
            eff = widget.graphicsEffect()
            if isinstance(eff, QGraphicsOpacityEffect):
                widget.setGraphicsEffect(None)

    def _pulse_media_icon(self):
        if not self.settings.get("ui_animations", True):
            self.media_btn.setIcon(icon("media", self.settings["accent"]))
            return
        self._media_pulse_state = not self._media_pulse_state
        color = self.settings["accent"] if self._media_pulse_state else self.icon_color()
        self.media_btn.setIcon(icon("media", color))

    def audible_pages(self):
        pages = []
        for i in range(self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, Pagina) and w.page().recentlyAudible():
                pages.append((i, w))
        return pages

    def update_media_controls(self):
        active = self.audible_pages()
        always = bool(self.settings.get("always_show_media", False))
        has_media = bool(active) or always
        self.media_action.setVisible(has_media)
        if active:
            self.media_btn.setIcon(icon("media", self.settings["accent"]))
        else:
            self._media_pulse_timer.stop()
            self.media_btn.setIcon(icon("media", self.icon_color()))

    def _poll_media_cards(self):
        if not self.media_menu.isVisible():
            self._media_poll_timer.stop()
            self._media_cards.clear()
            return
        for card in self._media_cards:
            card.refresh_state()

    def populate_media_menu(self):
        self.media_menu.clear()
        self._media_cards.clear()
        active = self.audible_pages()
        if not active:
            cur = self.huidige_page()
            if cur and not cur.is_start_page and not is_start(cur.url()):
                active = [(self.tabs.currentIndex(), cur)]
        if not active:
            self.media_menu.addAction("No media playing").setEnabled(False)
            return

        for idx, page in active:
            card = MediaDeckCard(self, idx, page)
            self._media_cards.append(card)
            action = QWidgetAction(self.media_menu)
            action.setDefaultWidget(card)
            self.media_menu.addAction(action)
            self.media_menu.addSeparator()
        self._media_poll_timer.start()

    def _on_dock_visibility(self, visible):
        if hasattr(self, "gemini_btn"):
            self.gemini_btn.setChecked(visible)
        if visible:
            self.sidebar.ensure_loaded()
            self.dock.setGraphicsEffect(None)

    def toggle_gemini(self):
        next_vis = not self.dock.isVisible()
        self.dock.setVisible(next_vis)
        if next_vis:
            self.sidebar.ensure_loaded()

    def _find_current(self):
        page = self.huidige_page()
        if page:
            page.findText(self.find_box.text())

    def run_bookmarklet(self, script_url):
        if not self.settings.get("allow_bookmarklets", True):
            self.statusBar().showMessage("Bookmarklets are disabled in Settings", 4000)
            return
        page = self.huidige_page()
        if not page:
            self.statusBar().showMessage("Open a webpage tab first", 3000)
            return
        code = script_url.strip()[len("javascript:"):]
        code = unquote(code)
        page.page().runJavaScript(code)
        self.statusBar().showMessage("Script executed", 2500)

    def navigate_from_bar(self):
        text = self.adres.text().strip()
        if text == SETTINGS_URL:
            self.open_settings()
            return
        if is_bookmarklet(text):
            self.run_bookmarklet(text)
            return
        page = self.huidige_page()
        if page:
            page.is_start_page = False
            page.setUrl(naar_url(text, self.settings["search"]))

    def sneltoets(self, toets, functie):
        actie = QAction(self)
        actie.setShortcut(QKeySequence(toets))
        actie.triggered.connect(lambda _=False: functie())
        self.addAction(actie)
        return actie

    def set_icon(self, target, name):
        self.icons.append((target, name))
        target.setIcon(icon(name, self.icon_color()))

    def icon_color(self):
        return "#d6d8e4" if self.settings["theme"] == "Dark" else "#33353d"

    def knop(self, balk, name, tekst, toets, functie):
        actie = self.sneltoets(toets, functie)
        actie.setText(tekst)
        self.set_icon(actie, name)
        actie.setToolTip(f"{tekst} ({toets})")
        balk.addAction(actie)

    def huidige(self):
        return self.tabs.currentWidget()

    def huidige_page(self):
        w = self.huidige()
        return w if isinstance(w, Pagina) else None

    def nieuw_tabblad(self, url=None, load=True):
        pagina = Pagina(self)
        index = self.tabs.addTab(pagina, "New tab")
        pagina.titleChanged.connect(lambda t, p=pagina: self.zet_titel(p, t))
        pagina.urlChanged.connect(lambda _, p=pagina: p is self.huidige() and self.werk_bij())
        pagina.loadStarted.connect(lambda p=pagina: self._load_started(p))
        pagina.loadProgress.connect(lambda value, p=pagina: self._load_progress(p, value))
        pagina.loadFinished.connect(lambda _, p=pagina: self._load_progress(p, 100))
        pagina.iconChanged.connect(lambda _: self.tabs.tabBar().update())
        pagina.loadFinished.connect(lambda _, p=pagina: p.setZoomFactor(self.settings["zoom"]))
        if url:
            pagina.setUrl(url)
        elif load:
            self.go_home(pagina)
        self.tabs.setCurrentIndex(index)
        return pagina

    def sluit_tabblad(self, index):
        if index < 0:
            return
        if self.tabs.count() == 1:
            self.close()
            return
        widget = self.tabs.widget(index)
        if isinstance(widget, Pagina) and not widget.is_start_page and not is_start(widget.url()):
            self.closed_tabs.append(widget.url().toString())
        self.tabs.removeTab(index)
        if isinstance(widget, Pagina):
            safe_dispose_view(widget)
        else:
            widget.deleteLater()
        self.update_media_controls()

    def close_settings_tab(self, tab_widget):
        idx = self.tabs.indexOf(tab_widget)
        if idx != -1:
            if self.tabs.count() == 1:
                self.nieuw_tabblad()
            self.tabs.removeTab(idx)
            tab_widget.deleteLater()

    def zet_titel(self, widget, titel):
        index = self.tabs.indexOf(widget)
        if index != -1:
            clean = titel or "New tab"
            widget._raw_title = clean
            show_idx = bool(self.settings.get("tab_show_index", False))
            label = f"{index + 1}. {clean}" if show_idx else clean
            self.tabs.setTabText(index, label[:25])
            self.tabs.setTabToolTip(index, clean)

    def werk_bij(self, *_):
        w = self.huidige()
        self._update_nav()
        if isinstance(w, SettingsTab):
            self.adres.setText(SETTINGS_URL)
            self.adres.setCursorPosition(0)
            self.animate_slide_in(w, offset_x=0, offset_y=12, duration=200)
            return
        if isinstance(w, Pagina):
            url = w.url()
            self.adres.setText("" if w.is_start_page or is_start(url) else url.toString())
            self.adres.setCursorPosition(0)
            if self.settings.get("ui_animations", False):
                mode = self.settings.get("tab_switch_anim", "None")
                if mode == "Slide":
                    self.animate_slide_in(w, offset_x=12, offset_y=0, duration=140)
                elif mode == "Fade":
                    self.animate_fade(w, 0.85, 1.0, 120)

    def _load_started(self, page):
        page.loading, page.progress = True, 5
        self.tabs.tabBar().start_spinner()
        self._update_nav()

    def _load_progress(self, page, value):
        page.progress = value
        if value >= 100:
            page.loading = False
            self.tabs.tabBar().update()
        self._update_nav()

    def _update_nav(self):
        page = self.huidige_page()
        web = bool(page) and not page.is_start_page and not is_start(page.url())
        self.back_action.setEnabled(bool(page) and page.history().canGoBack())
        self.forward_action.setEnabled(bool(page) and page.history().canGoForward())
        secure = web and page.url().scheme() == "https"
        self.address_icon.setIcon(icon("lock" if secure else "search", self.icon_color()))
        self.adres.set_progress(getattr(page, "progress", 0) if web else 0)

    def _sync_status_bar(self):
        # Only take up space while there is something to show.
        busy = bool(self.statusBar().currentMessage())
        self.statusBar().setVisible(busy and bool(self.settings.get("show_status_bar", True)))

    def load_folder_colors(self):
        try:
            data = json.loads(FOLDER_COLORS_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {str(k): str(v) for k, v in data.items() if v}
        except (OSError, ValueError):
            pass
        return {}

    def save_folder_colors(self):
        try:
            FOLDER_COLORS_FILE.write_text(json.dumps(self.folder_colors, indent=2), encoding="utf-8")
        except OSError:
            pass

    def set_folder_color(self, folder_name, color_hex=""):
        if color_hex:
            self.folder_colors[folder_name] = color_hex
        else:
            self.folder_colors.pop(folder_name, None)
        self.save_folder_colors()
        self.vul_menu()

    def pick_custom_folder_color(self, folder_name):
        initial = QColor(self.folder_colors.get(folder_name) or self.settings.get("accent", "#ffad5c"))
        chosen = QColorDialog.getColor(initial, self, f"Folder color: {folder_name}")
        if chosen.isValid():
            self.set_folder_color(folder_name, chosen.name())

    def _bookmark_folders(self):
        return sorted({
            str(x.get("folder", "")).strip()
            for x in self.bladwijzers
            if isinstance(x, dict) and str(x.get("folder", "")).strip()
        })

    def laad_bladwijzers(self):
        try:
            data = json.loads(BLADWIJZERS.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return [{"title": t, "url": u, "folder": ""} for u, t in data.items()]
            if isinstance(data, list):
                out = []
                for x in data:
                    if isinstance(x, dict) and "url" in x and "title" in x:
                        out.append({
                            "title": str(x["title"]),
                            "url": str(x["url"]),
                            "folder": str(x.get("folder", "")).strip(),
                            "icon": str(x.get("icon", "")).strip(),
                        })
                return out
            return []
        except (OSError, ValueError):
            return []

    def bewaar_bladwijzer(self):
        page = self.huidige_page()
        default_title = page.title() if page else ""
        default_url = "" if (not page or page.is_start_page or is_start(page.url())) else page.url().toString()
        dlg = BookmarkDialog(
            self,
            title=default_title,
            url=default_url,
            folders=self._bookmark_folders(),
            mode="Add bookmark or script",
        )
        if dlg.exec():
            name, url, folder, custom_icon = dlg.values()
            if name and url:
                self.bladwijzers.append({"title": name, "url": url, "folder": folder, "icon": custom_icon})
                self.store_bookmarks()
                self.statusBar().showMessage("Bookmark saved", 3000)

    def add_custom_bookmark(self, default_folder=""):
        dlg = BookmarkDialog(
            self,
            folder=default_folder,
            folders=self._bookmark_folders(),
            mode="Add bookmark or javascript: script",
        )
        if dlg.exec():
            name, url, folder, custom_icon = dlg.values()
            if name and url:
                self.bladwijzers.append({"title": name, "url": url, "folder": folder, "icon": custom_icon})
                self.store_bookmarks()
                self.statusBar().showMessage("Bookmark added", 3000)

    def add_folder_dialog(self):
        name, ok = QInputDialog.getText(self, "New bookmark folder", "Folder name:")
        folder = name.strip()
        if not ok or not folder:
            return
        if folder not in self._bookmark_folders():
            self.bladwijzers.append({"title": "Example", "url": "https://example.com", "folder": folder})
            self.store_bookmarks()
            self.statusBar().showMessage(f"Folder '{folder}' created", 3000)

    def rename_folder(self, old_folder):
        name, ok = QInputDialog.getText(self, "Rename folder", "New folder name:", text=old_folder)
        new_folder = name.strip()
        if not ok or not new_folder or new_folder == old_folder:
            return
        for item in self.bladwijzers:
            if item.get("folder", "") == old_folder:
                item["folder"] = new_folder
        self.store_bookmarks()

    def delete_folder(self, folder):
        self.bladwijzers = [x for x in self.bladwijzers if x.get("folder", "") != folder]
        self.store_bookmarks()

    def open_folder_in_tabs(self, folder_name):
        items = [x for x in self.bladwijzers if str(x.get("folder", "")).strip() == folder_name]
        opened = 0
        for item in items:
            url = item.get("url", "")
            if url and not is_bookmarklet(url):
                self.nieuw_tabblad(QUrl(url))
                opened += 1
        if opened:
            self.statusBar().showMessage(f"Opened {opened} bookmarks from '{folder_name}'", 3000)

    def export_bookmarks(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Export bookmarks", str(Path.home() / "eclipse_bookmarks.json"), "JSON (*.json)"
        )
        if path:
            Path(path).write_text(json.dumps(self.bladwijzers, indent=2), encoding="utf-8")
            self.statusBar().showMessage("Bookmarks exported", 3000)

    def import_bookmarks(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Import bookmarks", str(Path.home()), "JSON (*.json)"
        )
        if not path:
            return
        try:
            incoming = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.statusBar().showMessage("Invalid bookmarks JSON file", 4000)
            return
        if isinstance(incoming, list):
            seen = {(x.get("title", ""), x.get("url", ""), x.get("folder", "")) for x in self.bladwijzers}
            added = 0
            for item in incoming:
                if isinstance(item, dict) and item.get("title") and item.get("url"):
                    key = (str(item["title"]), str(item["url"]), str(item.get("folder", "")).strip())
                    if key not in seen:
                        seen.add(key)
                        self.bladwijzers.append({"title": key[0], "url": key[1], "folder": key[2], "icon": str(item.get("icon", "")).strip()})
                        added += 1
            self.store_bookmarks()
            self.statusBar().showMessage(f"Imported {added} new bookmarks", 3500)

    def store_bookmarks(self):
        BLADWIJZERS.write_text(json.dumps(self.bladwijzers, indent=2), encoding="utf-8")
        self.vul_menu()

    def open_bookmark(self, url):
        if is_bookmarklet(url):
            self.run_bookmarklet(url)
            return
        page = self.huidige_page()
        if page:
            page.is_start_page = False
            page.setUrl(QUrl(url))
        else:
            self.nieuw_tabblad(QUrl(url))

    def edit_bookmark(self, idx):
        item = self.bladwijzers[idx]
        dlg = BookmarkDialog(
            self,
            title=item["title"],
            url=item["url"],
            folder=item.get("folder", ""),
            folders=self._bookmark_folders(),
            custom_icon=item.get("icon", ""),
            mode="Edit bookmark",
        )
        if dlg.exec():
            name, url, folder, custom_icon = dlg.values()
            if name and url:
                self.bladwijzers[idx] = {"title": name, "url": url, "folder": folder, "icon": custom_icon}
                self.store_bookmarks()

    def move_bookmark(self, idx, delta):
        target = idx + delta
        if 0 <= target < len(self.bladwijzers):
            self.bladwijzers[idx], self.bladwijzers[target] = (
                self.bladwijzers[target], self.bladwijzers[idx]
            )
            self.store_bookmarks()

    def delete_bookmark(self, idx):
        if 0 <= idx < len(self.bladwijzers):
            self.bladwijzers.pop(idx)
            self.store_bookmarks()

    def bar_context_menu(self, position):
        menu = QMenu(self)
        menu.addAction("Add bookmark / script...", self.add_custom_bookmark)
        menu.addAction("New folder...", self.add_folder_dialog)
        menu.addAction("Hide bookmarks bar", self.toggle_bar)
        menu.exec(self.bar.mapToGlobal(position))

    def folder_context(self, button, folder_name, folder_menu, position):
        menu = QMenu(self)
        menu.addAction(f"Open folder ({folder_name})", lambda b=button, m=folder_menu: m.exec(b.mapToGlobal(b.rect().bottomLeft())))
        menu.addAction("Open all in new tabs", lambda f=folder_name: self.open_folder_in_tabs(f))
        menu.addAction("Add bookmark here...", lambda f=folder_name: self.add_custom_bookmark(f))
        menu.addSeparator()
        color_menu = menu.addMenu("Folder color")
        for label, hex_val in FOLDER_COLOR_PRESETS:
            act = color_menu.addAction(label, lambda f=folder_name, h=hex_val: self.set_folder_color(f, h))
            if hex_val:
                pm = QPixmap(14, 14)
                pm.fill(QColor(hex_val))
                act.setIcon(QIcon(pm))
        color_menu.addSeparator()
        color_menu.addAction("Custom color...", lambda f=folder_name: self.pick_custom_folder_color(f))
        menu.addAction("Rename folder...", lambda f=folder_name: self.rename_folder(f))
        menu.addAction("Delete folder", lambda f=folder_name: self.delete_folder(f))
        menu.exec(button.mapToGlobal(position))

    def bookmark_context(self, button, idx, position):
        url = self.bladwijzers[idx]["url"]
        menu = QMenu(self)
        if is_bookmarklet(url):
            menu.addAction("Run script", lambda u=url: self.run_bookmarklet(u))
        else:
            menu.addAction("Open in new tab", lambda u=url: self.nieuw_tabblad(QUrl(u)))
        menu.addSeparator()
        menu.addAction("Edit...", lambda i=idx: self.edit_bookmark(i))
        menu.addAction("Move left", lambda i=idx: self.move_bookmark(i, -1))
        menu.addAction("Move right", lambda i=idx: self.move_bookmark(i, 1))
        menu.addSeparator()
        menu.addAction("Delete", lambda i=idx: self.delete_bookmark(i))
        menu.addAction("Add new bookmark / script...", self.add_custom_bookmark)
        menu.exec(button.mapToGlobal(position))

    def _folder_menu(self, parent, folder_name, items_with_idx):
        menu = QMenu(folder_name[:60], parent)
        menu.addAction(f"Open all ({len(items_with_idx)}) in new tabs", lambda f=folder_name: self.open_folder_in_tabs(f))
        menu.addAction("Add bookmark here...", lambda f=folder_name: self.add_custom_bookmark(f))
        color_menu = menu.addMenu("Folder color")
        for label, hex_val in FOLDER_COLOR_PRESETS:
            act = color_menu.addAction(label, lambda f=folder_name, h=hex_val: self.set_folder_color(f, h))
            if hex_val:
                pm = QPixmap(14, 14)
                pm.fill(QColor(hex_val))
                act.setIcon(QIcon(pm))
        color_menu.addSeparator()
        color_menu.addAction("Custom color...", lambda f=folder_name: self.pick_custom_folder_color(f))
        menu.addAction("Rename folder...", lambda f=folder_name: self.rename_folder(f))
        menu.addAction("Delete folder", lambda f=folder_name: self.delete_folder(f))
        menu.addSeparator()
        for idx, item in items_with_idx:
            title, url = item["title"], item["url"]
            sub = menu.addMenu(title[:60])
            if is_bookmarklet(url):
                sub.addAction("Run script", lambda u=url: self.run_bookmarklet(u))
            else:
                sub.addAction("Open", lambda u=url: self.open_bookmark(u))
            sub.addAction("Edit...", lambda i=idx: self.edit_bookmark(i))
            sub.addAction("Delete", lambda i=idx: self.delete_bookmark(i))
        return menu

    def vul_menu(self):
        self.menu.clear()
        self.bar.clear()
        color = self.icon_color()
        show_icons = self.settings.get("bookmarks_show_icons", True)

        self.menu.addAction("Bookmark current tab  (Ctrl+D)", self.bewaar_bladwijzer)
        self.menu.addAction("Add bookmark / script...", self.add_custom_bookmark)
        self.menu.addAction("New folder...", self.add_folder_dialog)
        self.menu.addSeparator()
        self.menu.addAction("Export bookmarks (JSON)...", self.export_bookmarks)
        self.menu.addAction("Import bookmarks (JSON)...", self.import_bookmarks)
        self.menu.addSeparator()

        if not self.bladwijzers:
            self.menu.addAction("No bookmarks yet (press Ctrl+D)").setEnabled(False)
            self.bar.addWidget(QLabel("Press Ctrl+D to bookmark a page"))
            return

        folders_map = {}
        root_items = []
        for idx, item in enumerate(self.bladwijzers):
            folder = str(item.get("folder", "")).strip()
            if folder:
                folders_map.setdefault(folder, []).append((idx, item))
            else:
                root_items.append((idx, item))

        # Folders first on bookmarks bar & menu
        for folder_name in sorted(folders_map.keys()):
            items_with_idx = folders_map[folder_name]
            fmenu = self._folder_menu(self.menu, folder_name, items_with_idx)
            self.menu.addMenu(fmenu)

            f_color = self.folder_colors.get(folder_name, "")
            fbtn = QToolButton(text=folder_name[:18].replace("&", "&&"), toolTip=f"Folder: {folder_name} (left-click: open, right-click: options)")
            fbtn.setObjectName("bookmark")
            fbtn.setIcon(icon("folder", f_color or color))
            fbtn.setIconSize(QSize(14, 14))
            fbtn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            fbtn.clicked.connect(lambda _=False, b=fbtn, m=fmenu: m.exec(b.mapToGlobal(b.rect().bottomLeft())))
            fbtn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            fbtn.customContextMenuRequested.connect(
                lambda pos, b=fbtn, fn=folder_name, fm=fmenu: self.folder_context(b, fn, fm, pos)
            )
            self.bar.addWidget(fbtn)

        for idx, item in root_items:
            title, url = item["title"], item["url"]
            sub = self.menu.addMenu(title[:60])
            if is_bookmarklet(url):
                sub.addAction("Run script", lambda u=url: self.run_bookmarklet(u))
            else:
                sub.addAction("Open", lambda u=url: self.open_bookmark(u))
            sub.addAction("Edit...", lambda i=idx: self.edit_bookmark(i))
            sub.addAction("Delete", lambda i=idx: self.delete_bookmark(i))

            custom_icon = str(item.get("icon", "")).strip()
            btn_label = f"{custom_icon} {title[:20]}".strip() if custom_icon else title[:22]
            button = QToolButton(text=btn_label.replace("&", "&&"), toolTip=url[:200])
            if show_icons and not custom_icon:
                button.setIcon(icon("script" if is_bookmarklet(url) else "bookmark", color))
                button.setIconSize(QSize(14, 14))
                button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            else:
                button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
            button.setObjectName("bookmark")
            button.clicked.connect(lambda _=False, u=url: self.open_bookmark(u))
            button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            button.customContextMenuRequested.connect(
                lambda pos, b=button, i=idx: self.bookmark_context(b, i, pos)
            )
            self.bar.addWidget(button)

    def toggle_bar(self):
        self.settings["bookmarks_bar"] = not self.settings["bookmarks_bar"]
        self.save_settings()
        self.bar.setVisible(self.settings["bookmarks_bar"])
        if self.settings["bookmarks_bar"]:
            self.animate_slide_in(self.bar, offset_x=0, offset_y=-8, duration=180)

    def enable_extensions(self):
        if not self.extensions:
            return
        for info in self.extensions.extensions():
            if not info.isEnabled():
                self.extensions.setExtensionEnabled(info, True)

    def extension_added(self, info):
        if info.error():
            self.statusBar().showMessage(f"Extension failed: {info.error()}", 8000)
        else:
            self.extensions.setExtensionEnabled(info, True)
            sidebar_url = extension_sidebar_url(info)
            if not sidebar_url.isEmpty():
                self.open_sidebar(info, sidebar_url)
            self.statusBar().showMessage(f"Extension active: {info.name()}", 5000)

    def fill_extensions(self):
        self.ext_menu.clear()
        if self.extensions is None:
            self.ext_menu.addAction("Update PyQt6-WebEngine to 6.10+").setEnabled(False)
            return
        self.ext_menu.addAction("Add unpacked folder...", self.add_folder)
        self.ext_menu.addAction("Add .zip...", self.add_zip)
        self.ext_menu.addSeparator()
        for info in self.extensions.extensions():
            if not info.isInstalled():
                continue
            sub = self.ext_menu.addMenu(info.name())
            sidebar_url = extension_sidebar_url(info)
            if not sidebar_url.isEmpty():
                sub.addAction("Open sidebar", lambda i=info, u=sidebar_url: self.open_sidebar(i, u))
            if not info.actionPopupUrl().isEmpty():
                sub.addAction("Open popup", lambda i=info: self.open_popup(i))
                sub.addAction("Open popup in sidebar", lambda i=info: self.open_sidebar(i, i.actionPopupUrl()))
            sub.addAction("Open custom sidebar URL...", lambda i=info: self.open_custom_sidebar(i))
            on = info.isEnabled()
            sub.addAction("Disable" if on else "Enable",
                          lambda i=info, o=on: self.extensions.setExtensionEnabled(i, not o))
            sub.addAction("Uninstall", lambda i=info: self.extensions.uninstallExtension(i))

    def add_folder(self):
        path = QFileDialog.getExistingDirectory(self, "Folder with manifest.json")
        if path:
            self.extensions.installExtension(path)

    def add_zip(self):
        path, _ = QFileDialog.getOpenFileName(self, "Extension zip", "", "Zip (*.zip)")
        if path:
            self.extensions.installExtension(path)

    def _ext_key(self, info):
        for attr in ("id", "extensionId"):
            fn = getattr(info, attr, None)
            if callable(fn):
                val = fn()
                if val:
                    return str(val)
        return info.name()

    def open_sidebar(self, info, url=None):
        target_url = url if (isinstance(url, QUrl) and not url.isEmpty()) else extension_sidebar_url(info)
        if target_url.isEmpty():
            target_url = info.actionPopupUrl()
        if target_url.isEmpty():
            self.statusBar().showMessage(f"No sidebar or popup URL found for {info.name()}", 5000)
            return
        key = self._ext_key(info)
        dock = self.extension_sidebars.get(key)
        if dock is None:
            dock = ExtensionSidebarDock(self, info, target_url)
            self.extension_sidebars[key] = dock
            self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)
            if self.dock.isVisible():
                self.tabifyDockWidget(self.dock, dock)
            dock.destroyed.connect(lambda _=None, k=key: self.extension_sidebars.pop(k, None))
        else:
            dock.url = target_url
            dock.view.setUrl(target_url)
        dock.show()
        dock.raise_()
        self.animate_slide_in(dock, offset_x=24, offset_y=0, duration=220)

    def open_custom_sidebar(self, info):
        from PyQt6.QtWidgets import QInputDialog
        text, ok = QInputDialog.getText(
            self,
            f"{info.name()} Sidebar URL",
            "Enter sidebar HTML path or chrome-extension:// URL:",
            text="sidepanel.html",
        )
        if not ok or not text.strip():
            return
        raw = text.strip()
        if "://" in raw:
            url = QUrl(raw)
        else:
            ext_id = self._ext_key(info)
            url = QUrl(f"chrome-extension://{ext_id}/{raw.lstrip('/')}")
        self.open_sidebar(info, url)

    def open_popup(self, info):
        popup = QWebEngineView(self)
        popup.setWindowFlag(Qt.WindowType.Window)
        popup.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        popup.setPage(QuietPage(self.profile, popup))
        popup.setWindowTitle(info.name())
        popup.resize(400, 600)
        popup.setUrl(info.actionPopupUrl())
        popup.show()

    def go_home(self, page):
        if not page:
            return
        if self.settings["home"] == "start":
            page.is_start_page = True
            page.setHtml(start_page(self.settings), QUrl("about:blank"))
        else:
            page.is_start_page = False
            page.setUrl(QUrl.fromUserInput(self.settings["home"]))

    def show_find(self):
        self.find_bar.show()
        self.animate_slide_in(self.find_bar, offset_x=0, offset_y=12, duration=170)
        self.find_box.setFocus()
        self.find_box.selectAll()

    def hide_find(self):
        self.find_bar.hide()
        page = self.huidige_page()
        if page:
            page.findText("")

    def reopen_tab(self):
        if self.closed_tabs:
            self.nieuw_tabblad(QUrl(self.closed_tabs.pop()))

    def save_pdf(self):
        page = self.huidige_page()
        if not page:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Save page as PDF", str(Path.home() / "page.pdf"), "PDF (*.pdf)"
        )
        if path:
            page.page().printToPdf(path)
            self.statusBar().showMessage(f"Saving PDF to {path}", 5000)

    def toggle_mute(self):
        page = self.huidige_page()
        if not page:
            return
        p = page.page()
        p.setAudioMuted(not p.isAudioMuted())
        self.statusBar().showMessage("Tab muted" if p.isAudioMuted() else "Tab unmuted", 3000)

    def populate_tabs_menu(self):
        self.tabs_menu.clear()
        self.tabs_menu.addAction("New tab (Ctrl+T)", lambda: self.nieuw_tabblad())
        self.tabs_menu.addSeparator()
        for i in range(self.tabs.count()):
            w = self.tabs.widget(i)
            title = (self.tabs.tabText(i) or "New tab").replace("&", "&&")
            if i == self.tabs.currentIndex():
                title = f"• {title}"
            self.tabs_menu.addAction(title, lambda idx=i: self.tabs.setCurrentIndex(idx))

    def populate_history_menu(self):
        self.history_menu.clear()
        if self.closed_tabs:
            self.history_menu.addAction("Reopen last closed tab (Ctrl+Shift+T)", self.reopen_tab)
            self.history_menu.addSeparator()
            for url in reversed(self.closed_tabs[-12:]):
                label = (url[:60] + "…") if len(url) > 60 else url
                self.history_menu.addAction(label.replace("&", "&&"), lambda u=url: self.nieuw_tabblad(QUrl(u)))
        else:
            self.history_menu.addAction("No closed tabs yet").setEnabled(False)

    def _notes_file(self):
        return NOTES_FILE

    def toggle_notes(self):
        if not hasattr(self, "notes_dock"):
            self.notes_dock = QDockWidget("Quick Notes", self)
            self.notes_dock.setMinimumWidth(260)
            container = QWidget()
            lay = QVBoxLayout(container)
            lay.setContentsMargins(8, 8, 8, 8)
            lay.setSpacing(6)
            self.notes_edit = QPlainTextEdit()
            self.notes_edit.setPlaceholderText("Jot down quick notes, links, or reminders...")
            nf = self._notes_file()
            if nf.exists():
                try:
                    self.notes_edit.setPlainText(nf.read_text(encoding="utf-8"))
                except OSError:
                    pass
            self.notes_edit.textChanged.connect(self._save_notes)
            lay.addWidget(self.notes_edit, 1)
            clear_btn = QPushButton("Clear notes")
            clear_btn.clicked.connect(lambda: self.notes_edit.clear())
            lay.addWidget(clear_btn)
            self.notes_dock.setWidget(container)
            self.notes_dock.visibilityChanged.connect(lambda v: hasattr(self, "notes_btn") and self.notes_btn.setChecked(v))
            self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.notes_dock)
            self.notes_dock.hide()
        next_vis = not self.notes_dock.isVisible()
        self.notes_dock.setVisible(next_vis)
        if next_vis:
            self.notes_edit.setFocus()

    def _save_notes(self):
        try:
            self._notes_file().write_text(self.notes_edit.toPlainText(), encoding="utf-8")
        except OSError:
            pass


    def can_edit(self, page):
        if page is None or page.is_start_page or is_start(page.url()):
            return False
        home = self.settings["home"]
        if home != "start":
            trim = lambda url: url.toString().rstrip("/")
            return trim(page.url()) != trim(QUrl.fromUserInput(home))
        return True

    def _editable_page(self):
        page = self.huidige_page()
        if self.can_edit(page):
            return page
        self.statusBar().showMessage("The homepage can't be edited. Open a website first.", 5000)
        return None

    def edit_page_text(self):
        page = self._editable_page()
        if page:
            page.setFocus()
            page.page().runJavaScript(EDIT_TEXT_JS)

    def change_all_text(self):
        page = self._editable_page()
        if not page:
            return
        text, ok = QInputDialog.getText(self, "Change all text", "Replace all text on this page with:", text="Pipi")
        if ok and text:
            page.page().runJavaScript(f"{CHANGE_TEXT_JS}({json.dumps(text)});")

    def change_all_images(self):
        page = self._editable_page()
        if not page:
            return
        url, ok = QInputDialog.getText(self, "Change all images", "Image address (URL):")
        url = url.strip()
        if ok and url:
            if "://" not in url and not url.startswith("data:"):
                url = "https://" + url
            page.page().runJavaScript(f"{CHANGE_IMAGES_JS}({json.dumps(url)});")

    def open_command_palette(self):
        actions = [
            ("New Tab", lambda: self.nieuw_tabblad()),
            ("Close Current Tab", lambda: self.sluit_tabblad(self.tabs.currentIndex())),
            ("Reopen Closed Tab", self.reopen_tab),
            ("Toggle AI Sidebar (Gemini / ChatGPT)", self.toggle_gemini),
            ("Toggle Quick Notes", self.toggle_notes),
            ("Toggle Fullscreen", self.toggle_fullscreen),
            ("Open Settings", self.open_settings),
            ("Find on Page", self.show_find),
            ("Edit Text on Page", self.edit_page_text),
            ("Change All Text", self.change_all_text),
            ("Change All Images", self.change_all_images),
            ("Capture Screenshot", self.sidebar.copy_screenshot),
            *[(f"Background: {n}", lambda n=n: self.apply_settings_tab_values({"background": n})) for n in SCENES],
            ("Theme: Space Eclipse (#ffad5c)", lambda: self.apply_settings_tab_values({"background": "Space", "accent": "#ffad5c", "space_corona_color": "#ffad5c"})),
            ("Theme: Cyberpunk Neon (#ff2a85)", lambda: self.apply_settings_tab_values({"background": "Cyberpunk", "accent": "#ff2a85", "space_corona_color": "#ff2a85"})),
            ("Theme: Catppuccin Mocha (#cba6f7)", lambda: self.apply_settings_tab_values({"background": "Catppuccin", "accent": "#cba6f7", "space_corona_color": "#cba6f7"})),
            ("Theme: Pulsar Cyan (#00f5d4)", lambda: self.apply_settings_tab_values({"background": "Pulsar", "accent": "#00f5d4", "space_corona_color": "#00f5d4"})),
        ]
        labels = [a[0] for a in actions]
        choice, ok = QInputDialog.getItem(self, "Command Palette", "Jump to action or theme:", labels, 0, False)
        if ok and choice:
            for lbl, fn in actions:
                if lbl == choice:
                    fn()
                    break

    def toggle_fullscreen(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def eventFilter(self, obj, event):
        if (
            event.type() == event.Type.KeyPress
            and event.key() == Qt.Key.Key_Escape
            and hasattr(self, "dock")
            and self.dock.isVisible()
        ):
            fw = QApplication.focusWidget()
            if (
                obj is self.dock
                or (isinstance(obj, QWidget) and self.dock.isAncestorOf(obj))
                or (isinstance(fw, QWidget) and (fw is self.dock or self.dock.isAncestorOf(fw)))
            ):
                self.sidebar.close_sidebar()
                return True
        return super().eventFilter(obj, event)

    def restore_session(self):
        urls = []
        if self.settings.get("clear_on_exit", False):
            try:
                SESSION_FILE.unlink(missing_ok=True)
            except OSError:
                pass
            self.nieuw_tabblad()
            return
        if self.settings["restore"]:
            try:
                urls = json.loads(SESSION_FILE.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
        for url in urls:
            if url and url != SETTINGS_URL:
                self.nieuw_tabblad(QUrl(url))
        if self.tabs.count() == 0:
            self.nieuw_tabblad()

    def play_startup_animation(self):
        return

    def closeEvent(self, event):
        if self.settings["restore"]:
            urls = []
            for i in range(self.tabs.count()):
                w = self.tabs.widget(i)
                if isinstance(w, Pagina) and not w.is_start_page and not is_start(w.url()):
                    urls.append(w.url().toString())
            SESSION_FILE.write_text(json.dumps(urls), encoding="utf-8")
        super().closeEvent(event)

    def apply_settings(self):
        c = self.settings
        force_dark = getattr(QWebEngineSettings.WebAttribute, "ForceDarkMode", None)
        if force_dark is not None:
            self.profile.settings().setAttribute(force_dark, c["dark_sites"])

        self.setWindowTitle(c["name"])
        panel_bg = "#2b2b2e" if c["theme"] == "Dark" else "#ffffff"
        app_icon = make_moon_icon(logo_color(c), panel_bg)
        self.setWindowIcon(app_icon)
        QApplication.instance().setWindowIcon(app_icon)
        if hasattr(self, "side_logo_label"):
            self.side_logo_label.setPixmap(make_moon_pixmap(28, logo_color(c), panel_bg))
        color = self.icon_color()
        for target, name in self.icons:
            target.setIcon(icon(name, color))
        self.vul_menu()
        self.update_media_controls()

        dark = c["theme"] == "Dark"
        frame, panel, field, hover, line, text, muted = (
            ("#18181a", "#28282b", "#1b1b1e", "#38383d", "#38383c", "#ececee", "#9b9ba2")
            if dark else
            ("#dcdce1", "#f8f8f9", "#ebebee", "#e4e4e8", "#d6d6db", "#1d1d1f", "#66666d")
        )
        accent = c["accent"]
        font_size = int(c.get("font_size", 13))
        tab_min_width = int(c.get("tab_min_width", 160))
        tab_radius = int(c.get("tab_radius", 6))
        custom_css = c.get("custom_css", "")
        side_style = c.get("side_style", "Solid")
        side_bg = "transparent" if side_style == "Transparent" else frame
        side_line = accent if side_style == "Accent Border" else line
        side_edge = "left" if c.get("side_position") == "Right" else "right"
        bar = self.tabs.tabBar()
        bar.colors = {"strip": frame, "active": panel, "hover": "#222225" if dark else "#e8e8ec",
                      "text": text, "muted": muted, "line": line, "accent": accent}
        bar.max_width = tab_min_width + 60
        bar.reflow()
        bar.update()
        self.adres.accent = accent
        self._update_nav()
        style_key = (dark, accent, font_size, tab_min_width, tab_radius, custom_css, side_style, side_edge)
        if style_key != self._last_style_key:
            self._last_style_key = style_key
            art = ui_art(muted)
            QApplication.instance().setStyleSheet(f"""
                QWidget {{ background: transparent; color: {text};
                    font-family: "Segoe UI Variable Text", "Segoe UI", "Inter", sans-serif;
                    font-size: {font_size}px; outline: none; }}
                QMainWindow, QDialog {{ background: {panel}; }}
                QMainWindow::separator {{ background: {line}; width: 1px; height: 1px; }}
                QToolTip {{ background: {panel}; color: {text}; border: 1px solid {line};
                    padding: 4px 7px; }}

                QWidget#tabStrip {{ background: {frame}; }}
                QTabBar::close-button {{ image: url("{art['close']}"); subcontrol-position: right;
                    border-radius: 4px; margin-right: 4px; width: 16px; height: 16px; }}
                QTabBar::close-button:hover {{ background: {line}; }}

                QToolBar {{ background: {panel}; border: none; border-bottom: 1px solid {line};
                    padding: 6px 8px; spacing: 4px; }}
                QToolBar#bookmarks {{ padding: 0 8px 4px 8px; spacing: 2px; }}
                QToolBar#side {{ background: {side_bg}; border: none;
                    border-{side_edge}: 1px solid {side_line}; padding: 8px 5px; spacing: 6px; }}
                QToolBar#side QToolButton {{ min-width: 30px; padding: 0 7px; }}

                QToolButton {{ background: transparent; border: none; border-radius: 6px; padding: 6px; }}
                QToolButton:hover {{ background: {hover}; }}
                QToolButton:pressed, QToolButton:checked {{ background: {line}; }}
                QToolButton::menu-indicator {{ image: none; }}
                QToolButton#bookmark {{ padding: 4px 8px; font-size: {max(10, font_size - 1)}px; }}
                QToolBar#side QToolButton:checked {{ background: {hover}; color: {accent};
                    border-left: 2px solid {accent}; }}
                QWidget#sideSep {{ background: {line}; }}

                QLineEdit {{ background: {field}; border: 1px solid {line}; border-radius: 5px;
                    padding: 4px 8px; min-height: 20px; selection-background-color: {accent};
                    selection-color: #ffffff; }}
                QLineEdit:focus {{ border-color: {accent}; }}
                QToolBar QLineEdit {{ border-radius: 8px; border-color: transparent;
                    padding: 5px 8px; margin: 0 6px; }}
                QToolBar QLineEdit:hover {{ border-color: {line}; }}
                QToolBar QLineEdit:focus {{ border-color: {accent}; }}

                QPushButton {{ background: {panel}; border: 1px solid {line}; border-radius: 5px;
                    padding: 5px 12px; }}
                QPushButton:hover {{ background: {hover}; }}
                QPushButton:pressed, QPushButton:checked {{ background: {line}; }}

                QPushButton#aiClose {{ padding: 4px 0; }}
                QMenu {{ background: {panel}; border: 1px solid {line}; padding: 6px; }}
                QMenu::item {{ padding: 6px 28px 6px 14px; border-radius: 5px; }}
                QMenu::item:selected {{ background: {hover}; }}
                QMenu::item:disabled {{ color: {muted}; }}
                QMenu::separator {{ height: 1px; background: {line}; margin: 5px 6px; }}

                QComboBox, QDoubleSpinBox, QSpinBox, QPlainTextEdit {{ background: {field};
                    border: 1px solid {line}; border-radius: 5px; padding: 4px 8px; }}
                QComboBox:focus, QDoubleSpinBox:focus, QSpinBox:focus, QPlainTextEdit:focus {{
                    border-color: {accent}; }}
                QComboBox::drop-down {{ border: none; width: 20px; }}
                QComboBox::down-arrow {{ image: url("{art['down']}"); width: 10px; height: 10px; }}
                QSpinBox::up-button, QDoubleSpinBox::up-button, QSpinBox::down-button,
                QDoubleSpinBox::down-button {{ border: none; width: 18px; }}
                QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url("{art['up']}");
                    width: 9px; height: 9px; }}
                QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url("{art['down']}");
                    width: 9px; height: 9px; }}
                QComboBox QAbstractItemView {{ background: {panel}; border: 1px solid {line};
                    selection-background-color: {hover}; selection-color: {text}; }}
                QSlider::groove:horizontal {{ height: 3px; background: {line}; }}
                QSlider::sub-page:horizontal {{ background: {accent}; }}
                QSlider::handle:horizontal {{ background: {text}; width: 12px; margin: -5px 0;
                    border-radius: 6px; }}
                QScrollBar:vertical {{ background: transparent; width: 9px; }}
                QScrollBar:horizontal {{ background: transparent; height: 9px; }}
                QScrollBar::handle {{ background: {line}; border-radius: 4px; min-height: 24px; }}
                QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
                QScrollArea {{ border: none; }}

                QCheckBox::indicator {{ width: 14px; height: 14px; border-radius: 3px;
                    border: 1px solid {muted}; background: {field}; }}
                QCheckBox::indicator:checked {{ background: {accent}; border-color: {accent};
                    image: url("{art['check']}"); }}

                QDockWidget::title {{ background: {panel}; border-bottom: 1px solid {line};
                    padding: 6px 10px; }}
                QStatusBar {{ background: {panel}; border-top: 1px solid {line}; color: {muted};
                    font-size: 12px; }}
                QProgressBar {{ background: {line}; border: none; max-height: 3px; }}
                QProgressBar::chunk {{ background: {accent}; }}

                QWidget#settingsNav {{ background: {panel}; border-right: 1px solid {line}; }}
                QLabel#settingsTitle {{ font-size: 16px; font-weight: 600; padding: 0 4px 6px; }}
                QLabel#settingsPageTitle {{ font-size: 18px; font-weight: 600; }}
                QPushButton#settingsNavBtn, QPushButton#settingsGhostBtn {{ background: transparent;
                    border: none; text-align: left; padding: 6px 10px; }}
                QPushButton#settingsNavBtn:hover, QPushButton#settingsGhostBtn:hover {{
                    background: {hover}; }}
                QPushButton#settingsNavBtn:checked {{ background: {hover}; font-weight: 600; }}
                QPushButton#settingsSaveBtn {{ background: {accent}; border-color: {accent};
                    color: #ffffff; }}
                QWidget#settingCard {{ border-bottom: 1px solid {line}; }}
                {custom_css}
            """)

        self.tabs.set_toolbar_position(c["toolbar"])
        self.bar.setVisible(c["bookmarks_bar"])
        self.home_action.setVisible(c["show_home"])
        self._sync_status_bar()

        if hasattr(self, "side_bar"):
            self.side_bar.setVisible(bool(c.get("side_visible", True)))
            self.tabs.set_side_bar(self.side_bar, c.get("side_position"))
            s_width = int(c.get("side_width", 56))
            s_icon = int(c.get("side_icon_size", 20))
            self.side_bar.setFixedWidth(s_width)
            self.side_bar.setIconSize(QSize(s_icon, s_icon))
            self.side_logo_action.setVisible(bool(c.get("side_show_logo", True)))
            self.side_sep_action.setVisible(bool(c.get("side_show_logo", True)))
            self.side_new_tab_action.setVisible(bool(c.get("side_show_new_tab", True)))
            self.side_ai_action.setVisible(bool(c.get("side_show_ai", True)))
            self.side_bookmarks_action.setVisible(bool(c.get("side_show_bookmarks", True)))
            self.side_downloads_action.setVisible(bool(c.get("side_show_downloads", True)))
            self.side_tabs_action.setVisible(bool(c.get("side_show_tabs", True)))
            self.side_history_action.setVisible(bool(c.get("side_show_history", True)))
            self.side_notes_action.setVisible(bool(c.get("side_show_notes", True)))
            self.side_screenshot_action.setVisible(bool(c.get("side_show_screenshot", True)))
            self.side_tools_action.setVisible(bool(c.get("side_show_tools", True)))
            self.side_fullscreen_action.setVisible(bool(c.get("side_show_fullscreen", True)))

        for i in range(self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, Pagina):
                w.setZoomFactor(c["zoom"])
        self.tabs.tabBar().close_mode = c.get("tab_close_mode", "Always")
        self.tabs.tabBar().sync_close_buttons()

    def save_settings(self):
        SETTINGS_FILE.write_text(json.dumps(self.settings, indent=2), encoding="utf-8")

    def zoom(self, step):
        value = self.settings["zoom"] + step if step else 1.0
        self.settings["zoom"] = round(min(3.0, max(0.5, value)), 1)
        self.save_settings()
        for i in range(self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, Pagina):
                w.setZoomFactor(self.settings["zoom"])

    def open_settings(self):
        for i in range(self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, SettingsTab):
                self.tabs.setCurrentIndex(i)
                return
        tab = SettingsTab(self, self.settings)
        idx = self.tabs.addTab(tab, "Settings")
        self.tabs.setCurrentIndex(idx)

    def apply_settings_tab_values(self, values):
        self.settings = {**self.settings, **values}
        self.save_settings()
        self.apply_settings()
        for i in range(self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, Pagina) and w.is_start_page:
                self.go_home(w)
        self.statusBar().showMessage("Settings saved", 3000)

    def download(self, item):
        folder = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DownloadLocation
        ) or str(Path.home())
        suggestion = str(Path(folder) / item.downloadFileName())
        path, _ = QFileDialog.getSaveFileName(self, "Save as", suggestion)
        if not path:
            item.cancel()
            return
        item.setDownloadDirectory(str(Path(path).parent))
        item.setDownloadFileName(Path(path).name)
        self.downloads.append(item)
        item.receivedBytesChanged.connect(lambda i=item: self.download_status(i))
        item.isFinishedChanged.connect(lambda i=item: self.download_status(i))
        item.accept()
        self.download_status(item)

    def download_text(self, item):
        states = type(item).DownloadState
        name = item.downloadFileName()
        if item.state() == states.DownloadCompleted:
            return f"{name}: done"
        if item.state() == states.DownloadCancelled:
            return f"{name}: cancelled"
        if item.state() == states.DownloadInterrupted:
            return f"{name}: failed ({item.interruptReasonString()})"
        total = item.totalBytes()
        if total > 0:
            return f"{name}: {item.receivedBytes() * 100 // total}%"
        return f"{name}: {item.receivedBytes() // 1024} KB"

    def download_status(self, item):
        self.statusBar().showMessage(self.download_text(item), 6000)

    def show_downloads(self):
        menu = QMenu(self)
        if not self.downloads:
            menu.addAction("No downloads yet").setEnabled(False)
        for item in reversed(self.downloads[-10:]):
            sub = menu.addMenu(self.download_text(item).replace("&", "&&"))
            path = str(Path(item.downloadDirectory()) / item.downloadFileName())
            sub.addAction("Open file", lambda p=path: self.open_local(p))
            sub.addAction("Open folder", lambda p=item.downloadDirectory(): self.open_local(p))
            if not item.isFinished():
                sub.addAction("Cancel", item.cancel)
        menu.exec(self.mapToGlobal(self.rect().center()))

    def open_local(self, path):
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(path)):
            self.statusBar().showMessage(f"Could not open {path}", 5000)

    def save_page(self):
        page = self.huidige_page()
        if page:
            page.page().triggerAction(QWebEnginePage.WebAction.SavePage)

    def inspect(self, page):
        page.setDevToolsPage(self.dev_view.page())
        self.dev_dock.show()
        self.animate_slide_in(self.dev_dock, offset_x=0, offset_y=24, duration=220)
        page.triggerAction(QWebEnginePage.WebAction.InspectElement)

    def toggle_inspector(self):
        if self.dev_dock.isVisible():
            self.dev_dock.hide()
        else:
            page = self.huidige_page()
            if page:
                page.setDevToolsPage(self.dev_view.page())
            self.dev_dock.show()
            self.animate_slide_in(self.dev_dock, offset_x=0, offset_y=24, duration=220)

    def reload_page(self):
        page = self.huidige_page()
        if not page:
            return
        if page.is_start_page or is_start(page.url()):
            self.go_home(page)
        else:
            page.reload()

    def web_fullscreen(self, request):
        request.accept()
        if request.toggleOn():
            self.was_fullscreen = self.isFullScreen()
            self.hidden_bars = [
                w for w in self.findChildren(QToolBar)
                + [self.dock, self.dev_dock, *self.extension_sidebars.values(), self.statusBar(), self.tabs.strip]
                if w.isVisible()
            ]
            for widget in self.hidden_bars:
                widget.hide()
            self.showFullScreen()
        else:
            for widget in getattr(self, "hidden_bars", []):
                widget.show()
            if not getattr(self, "was_fullscreen", False):
                self.showNormal()


if __name__ == "__main__":
    import os
    os.environ.setdefault("QT_LOGGING_RULES", "qt.qpa.window=false;qt.webenginecontext.debug=false")
    sys.argv.extend([
        "--disable-webgpu",
        "--enable-unsafe-swiftshader",
        "--log-level=3",
        "--enable-features=BackForwardCache,ParallelDownloading",
        "--enable-parallel-downloading",
    ])
    if os.name == "nt":  # makes Windows use the moon icon on the taskbar
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Eclipse.Browser")
    app = QApplication(sys.argv)
    venster = Browser()
    venster.show()
    code = app.exec()
    # Delete the pages before the profile, so cookies and cache are written out properly.
    profile = venster.profile
    sip.delete(venster)
    sip.delete(profile)
    sys.exit(code)
