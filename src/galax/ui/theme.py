"""GALAX GPU MASTER - 视觉主题与全局样式（深色 / 浅色，可跟随系统）"""
from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QGraphicsDropShadowEffect

# ---------------------------------------------------------------- 调色板
DARK = {
    "name": "dark",
    "BG": "#06070B",
    "BG_SOFT": "#0A0C12",
    "PANEL": "#0C0F16",
    "CARD": "#11151E",
    "CARD_HI": "#151A25",
    "CARD_HOVER": "#171D2A",
    "CARD_TOP": "#141A26",
    "CARD_TOP_HI": "#18202E",
    "CARD_BOTTOM": "#0E121A",
    "CARD_BOTTOM_HI": "#111722",
    "BORDER": "#1E2433",
    "BORDER_HI": "#2A3245",
    "BORDER_SOFT": "#171C27",
    "TEXT": "#E8ECF5",
    "TEXT_DIM": "#A6B0C4",
    "MUTED": "#6E7889",
    "ACCENT": "#25D0F0",
    "ACCENT_DEEP": "#0BA5C6",
    "VIOLET": "#8B5CF6",
    "VIOLET_SOFT": "#6D4AE0",
    "OK": "#2FD98A",
    "WARN": "#FFB020",
    "DANGER": "#FF4D62",
    "FIELD_BG": "#0E1219",
    "NAV_HOVER": "#121722",
    "NAV_ACTIVE_TEXT": "#FFFFFF",
    "SIDEBAR_TOP": "#0A0D14",
    "SIDEBAR_BOTTOM": "#070910",
    "TRACK": "#1B2231",
    "ROW_LINE": "#171C27",
    "SEL_BG": "#1D2637",
    "HANDLE": "#FFFFFF",
    "HIGHLIGHT_TEXT": "#FFFFFF",
}

LIGHT = {
    "name": "light",
    "BG": "#F3F5FA",
    "BG_SOFT": "#EAEEF6",
    "PANEL": "#FFFFFF",
    "CARD": "#FFFFFF",
    "CARD_HI": "#FFFFFF",
    "CARD_HOVER": "#F6F8FC",
    "CARD_TOP": "#FFFFFF",
    "CARD_TOP_HI": "#F8FAFF",
    "CARD_BOTTOM": "#FBFCFE",
    "CARD_BOTTOM_HI": "#F3F6FC",
    "BORDER": "#DCE2EE",
    "BORDER_HI": "#BCC7D9",
    "BORDER_SOFT": "#E8ECF4",
    "TEXT": "#101725",
    "TEXT_DIM": "#39445A",
    "MUTED": "#68738A",
    "ACCENT": "#0E9DBE",
    "ACCENT_DEEP": "#0B7F9B",
    "VIOLET": "#6A46D8",
    "VIOLET_SOFT": "#5A39CE",
    "OK": "#0F9A58",
    "WARN": "#C47500",
    "DANGER": "#D2293F",
    "FIELD_BG": "#FFFFFF",
    "NAV_HOVER": "#EDF1F9",
    "NAV_ACTIVE_TEXT": "#0A1220",
    "SIDEBAR_TOP": "#FFFFFF",
    "SIDEBAR_BOTTOM": "#F1F4FA",
    "TRACK": "#DFE5F0",
    "ROW_LINE": "#EDF0F7",
    "SEL_BG": "#E2F5FA",
    "HANDLE": "#FFFFFF",
    "HIGHLIGHT_TEXT": "#FFFFFF",
}

# 甘城猫猫：取壁纸里的云白 + 天空蓝 + 耳尖粉，浅色底、白卡片、可透出壁纸
GCMM = {
    "name": "gcmm",
    "BG": "#E9F2FC",
    "BG_SOFT": "#E1ECF9",
    "PANEL": "#FFFFFF",
    "CARD": "#FFFFFF",
    "CARD_HI": "#FFFFFF",
    "CARD_HOVER": "#F5FAFF",
    "CARD_TOP": "#FFFFFF",
    "CARD_TOP_HI": "#F8FCFF",
    "CARD_BOTTOM": "#FBFDFF",
    "CARD_BOTTOM_HI": "#F1F8FF",
    "BORDER": "#D2E3F6",
    "BORDER_HI": "#AFC9E6",
    "BORDER_SOFT": "#E4EFFB",
    "TEXT": "#22303F",
    "TEXT_DIM": "#46586C",
    "MUTED": "#7A8CA3",
    "ACCENT": "#4C9BD6",
    "ACCENT_DEEP": "#2F87C4",
    "VIOLET": "#E48AA8",
    "VIOLET_SOFT": "#D9729A",
    "OK": "#2FA36A",
    "WARN": "#CC8A1E",
    "DANGER": "#D64D68",
    "FIELD_BG": "#FFFFFF",
    "NAV_HOVER": "#E8F3FE",
    "NAV_ACTIVE_TEXT": "#12314C",
    "SIDEBAR_TOP": "#F7FBFF",
    "SIDEBAR_BOTTOM": "#E6F0FB",
    "TRACK": "#DCE9F7",
    "ROW_LINE": "#EDF4FC",
    "SEL_BG": "#DBEDFF",
    "HANDLE": "#FFFFFF",
    "HIGHLIGHT_TEXT": "#FFFFFF",
}

PALETTES = {"dark": DARK, "light": LIGHT, "gcmm": GCMM}

RADIUS = 14

# 当前生效的调色板（由 apply() 写入模块全局量，其余模块直接读 theme.XXX）
BG = DARK["BG"]
BG_SOFT = DARK["BG_SOFT"]
PANEL = DARK["PANEL"]
CARD = DARK["CARD"]
CARD_HI = DARK["CARD_HI"]
CARD_HOVER = DARK["CARD_HOVER"]
CARD_TOP = DARK["CARD_TOP"]
CARD_TOP_HI = DARK["CARD_TOP_HI"]
CARD_BOTTOM = DARK["CARD_BOTTOM"]
CARD_BOTTOM_HI = DARK["CARD_BOTTOM_HI"]
BORDER = DARK["BORDER"]
BORDER_HI = DARK["BORDER_HI"]
BORDER_SOFT = DARK["BORDER_SOFT"]
TEXT = DARK["TEXT"]
TEXT_DIM = DARK["TEXT_DIM"]
MUTED = DARK["MUTED"]
ACCENT = DARK["ACCENT"]
ACCENT_DEEP = DARK["ACCENT_DEEP"]
VIOLET = DARK["VIOLET"]
VIOLET_SOFT = DARK["VIOLET_SOFT"]
OK = DARK["OK"]
WARN = DARK["WARN"]
DANGER = DARK["DANGER"]
FIELD_BG = DARK["FIELD_BG"]
NAV_HOVER = DARK["NAV_HOVER"]
NAV_ACTIVE_TEXT = DARK["NAV_ACTIVE_TEXT"]
SIDEBAR_TOP = DARK["SIDEBAR_TOP"]
SIDEBAR_BOTTOM = DARK["SIDEBAR_BOTTOM"]
TRACK = DARK["TRACK"]
ROW_LINE = DARK["ROW_LINE"]
SEL_BG = DARK["SEL_BG"]
HANDLE = DARK["HANDLE"]
HIGHLIGHT_TEXT = DARK["HIGHLIGHT_TEXT"]

_current = DARK
CARD_ALPHA = 255


def _refresh_qcolors():
    global ACCENT_Q, VIOLET_Q, TEXT_Q, DIM_Q, MUTED_Q, BORDER_Q
    ACCENT_Q = QColor(ACCENT)
    VIOLET_Q = QColor(VIOLET)
    TEXT_Q = QColor(TEXT)
    DIM_Q = QColor(TEXT_DIM)
    MUTED_Q = QColor(MUTED)
    BORDER_Q = QColor(BORDER)


_refresh_qcolors()


def apply(name):
    """切换调色板（dark / light / gcmm），并刷新模块级颜色与 QColor 缓存。"""
    global _current, CARD_ALPHA
    pal = PALETTES.get(name) or DARK
    _current = pal
    CARD_ALPHA = 238 if pal["name"] == "gcmm" else 255
    g = globals()
    for k, v in pal.items():
        if k != "name":
            g[k] = v
    _refresh_qcolors()
    return pal["name"]


def current_name():
    return _current["name"]


def is_light():
    return _current["name"] in ("light", "gcmm")


# ---------------------------------------------------------------- 壁纸（甘城猫猫）
_wall = None
_wall_path = ""


def wallpaper_path():
    """壁纸文件位置：打包后找 exe 同级 / _MEIPASS，源码运行找 app 目录。"""
    import os
    import sys
    from ..core import settings as settings_mod
    roots = []
    if getattr(sys, "frozen", False):
        roots += [os.path.dirname(sys.executable), getattr(sys, "_MEIPASS", "")]
    else:
        base = settings_mod.app_root()
        parent = os.path.dirname(base)
        roots += [base, parent,
                  os.path.join(base, "app"), os.path.join(parent, "app")]
    for root in roots:
        if not root:
            continue
        for name in ("gcmm_wallpaper.jpg", os.path.join("app", "gcmm_wallpaper.jpg")):
            p = os.path.join(root, name)
            if os.path.isfile(p):
                return p
    return ""


def has_wallpaper():
    return _current["name"] == "gcmm"


def paint_window_bg(painter, rect):
    """窗口底层：先铺主题底色；猫猫主题再叠一层低透明度壁纸 + 白色雾化，保证文字可读。"""
    global _wall, _wall_path
    painter.fillRect(rect, QColor(BG))
    if not has_wallpaper():
        return
    p = wallpaper_path()
    if not p:
        return
    if _wall is None or _wall_path != p:
        _wall = QPixmap(p)
        _wall_path = p
    if _wall.isNull():
        return
    scaled = _wall.scaled(rect.size(),
                          Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                          Qt.TransformationMode.SmoothTransformation)
    x = (rect.width() - scaled.width()) // 2
    y = (rect.height() - scaled.height()) // 2
    painter.setOpacity(0.52)
    painter.drawPixmap(x, y, scaled)
    painter.setOpacity(1.0)
    veil = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    veil.setColorAt(0.0, QColor(255, 255, 255, 86))
    veil.setColorAt(1.0, QColor(233, 242, 252, 112))
    painter.fillRect(rect, veil)


def system_preference():
    """读取 Windows“应用模式”设置（0 深色 / 1 浅色），读不到时退回深色。"""
    try:
        import winreg
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
        val, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
        return "light" if int(val) == 1 else "dark"
    except Exception:
        pass
    try:                                    # 退回 Qt 自己的判断
        from PySide6.QtGui import QGuiApplication
        hints = QGuiApplication.styleHints()
        scheme = hints.colorScheme()
        if scheme == Qt.ColorScheme.Light:
            return "light"
    except Exception:
        pass
    return "dark"


def resolve(setting):
    """设置值（system / dark / light）→ 实际调色板名"""
    if setting == "system" or not setting:
        return system_preference()
    return setting if setting in PALETTES else "dark"


def font(size=13, weight=QFont.Weight.Normal, mono=False, letter_spacing=0.0):
    if mono:
        fam = "Consolas"
    else:
        fam = "Microsoft YaHei UI"
    f = QFont(fam, size)
    f.setWeight(weight)
    f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    if letter_spacing:
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, letter_spacing)
    return f


def grad_h(color_a, color_b, x1=0.0, x2=1.0):
    g = QLinearGradient(QPointF(x1, 0), QPointF(x2, 0))
    g.setColorAt(0.0, QColor(color_a))
    g.setColorAt(1.0, QColor(color_b))
    return g


def soft_shadow(widget, radius=28, dy=8, alpha=110, color="#000000"):
    eff = QGraphicsDropShadowEffect(widget)
    c = QColor(color)
    c.setAlpha(alpha)
    eff.setColor(c)
    eff.setBlurRadius(radius)
    eff.setOffset(0, dy)
    widget.setGraphicsEffect(eff)
    return eff


def apply_dark_titlebar(widget):
    """Windows 10/11 原生标题栏跟随主题（深色/浅色）"""
    try:
        import ctypes
        hwnd = int(widget.winId())
        dark = 0 if is_light() else 1
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE（新旧编号）
            value = ctypes.c_int(dark)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attr, ctypes.byref(value), ctypes.sizeof(value))
        if not is_light():
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, 35, ctypes.byref(ctypes.c_int(0x00100B08)), ctypes.sizeof(ctypes.c_int))
    except Exception:
        pass


def qss():
    gcmm = _current["name"] == "gcmm"
    root_css = ("#Root { background: transparent; }" if gcmm
                else f"#Root {{ background: {BG}; }}")
    sidebar_css = (
        "#Sidebar { background: rgba(247,251,255,0.86);"
        " border-right: 1px solid rgba(210,227,246,0.9); }" if gcmm else
        f"#Sidebar {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1,"
        f" stop:0 {SIDEBAR_TOP}, stop:1 {SIDEBAR_BOTTOM});"
        f" border-right: 1px solid {BORDER_SOFT}; }}")
    return f"""
* {{
    font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI";
    outline: 0;
}}
QWidget {{
    color: {TEXT};
    background: transparent;
}}
QMainWindow {{
    background: {BG};
}}
{root_css}
QToolTip {{
    background: {CARD_HI};
    color: {TEXT};
    border: 1px solid {BORDER_HI};
    border-radius: 6px;
    padding: 6px 9px;
}}

/* ---------------- 侧边栏 ---------------- */
{sidebar_css}
#NavItem {{
    border: none;
    border-radius: 10px;
    background: transparent;
    color: {TEXT_DIM};
    text-align: left;
    padding: 0px 12px 0px 14px;
    font-size: 13px;
}}
#NavItem:hover {{
    background: {NAV_HOVER};
    color: {TEXT};
}}
#NavItem:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 rgba(37,208,240,0.16), stop:1 rgba(139,92,246,0.05));
    color: {NAV_ACTIVE_TEXT};
    font-weight: 600;
}}

/* ---------------- 通用文字 ---------------- */
#PageTitle {{ font-size: 21px; font-weight: 700; color: {TEXT}; }}
#PageSub {{ font-size: 12px; color: {MUTED}; }}
#CardTitle {{ font-size: 13px; font-weight: 600; color: {TEXT}; }}
#CardHint {{ font-size: 11px; color: {MUTED}; }}
#Metric {{ font-size: 26px; font-weight: 700; color: {TEXT}; }}
#MetricUnit {{ font-size: 12px; color: {MUTED}; }}
#Mono {{ font-family: "Consolas"; }}

/* ---------------- 按钮 ---------------- */
QPushButton#Primary {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {ACCENT_DEEP}, stop:1 {VIOLET_SOFT});
    color: {HIGHLIGHT_TEXT};
    border: none;
    border-radius: 9px;
    padding: 9px 18px;
    font-size: 13px;
    font-weight: 600;
}}
QPushButton#Primary:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {ACCENT}, stop:1 {VIOLET});
}}
QPushButton#Primary:pressed {{ padding-top: 10px; padding-bottom: 8px; }}
QPushButton#Primary:disabled {{ background: {BORDER_SOFT}; color: {MUTED}; }}

QPushButton#Ghost {{
    background: {CARD_HI};
    color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: 9px;
    padding: 8px 15px;
    font-size: 12.5px;
}}
QPushButton#Ghost:hover {{ background: {CARD_HOVER}; border-color: {BORDER_HI}; color: {TEXT}; }}
QPushButton#Ghost:pressed {{ background: {BG_SOFT}; }}
QPushButton#Ghost:disabled {{ color: {MUTED}; border-color: {BORDER_SOFT}; background: {BG_SOFT}; }}

QPushButton#Danger {{
    background: rgba(255,77,98,0.12);
    color: {DANGER};
    border: 1px solid rgba(255,77,98,0.35);
    border-radius: 9px;
    padding: 8px 15px;
    font-size: 12.5px;
}}
QPushButton#Danger:hover {{ background: rgba(255,77,98,0.2); }}
QPushButton#Danger:disabled {{ color: {MUTED}; border-color: {BORDER_SOFT}; background: {BG_SOFT}; }}

QPushButton#Link {{
    background: transparent; border: none; color: {ACCENT};
    font-size: 12px; padding: 2px 4px;
}}
QPushButton#Link:hover {{ color: {ACCENT_DEEP}; text-decoration: underline; }}

/* ---------------- 输入 ---------------- */
QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox {{
    background: {FIELD_BG};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 6px 10px;
    color: {TEXT};
    font-size: 12.5px;
    selection-background-color: {ACCENT_DEEP};
}}
QComboBox:hover, QLineEdit:hover {{ border-color: {BORDER_HI}; }}
QComboBox:focus, QLineEdit:focus {{ border-color: {ACCENT_DEEP}; }}
QComboBox::drop-down {{ border: none; width: 20px; }}
QComboBox QAbstractItemView {{
    background: {CARD_HI};
    border: 1px solid {BORDER_HI};
    border-radius: 8px;
    padding: 4px;
    selection-background-color: {SEL_BG};
    color: {TEXT};
    outline: none;
}}

/* ---------------- 表格 ---------------- */
QTableWidget, QTableView {{
    background: transparent;
    border: none;
    gridline-color: transparent;
    color: {TEXT};
    font-size: 12.5px;
    selection-background-color: {SEL_BG};
    selection-color: {TEXT};
}}
QTableWidget::item {{ padding: 6px 8px; border-bottom: 1px solid {ROW_LINE}; }}
QHeaderView::section {{
    background: transparent;
    color: {MUTED};
    border: none;
    border-bottom: 1px solid {BORDER};
    padding: 8px;
    font-size: 11.5px;
    font-weight: 600;
}}
QTableCornerButton::section {{ background: transparent; border: none; }}

/* ---------------- 滚动条 ---------------- */
QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{
    background: {TRACK}; border-radius: 4px; min-height: 32px;
}}
QScrollBar::handle:vertical:hover {{ background: {BORDER_HI}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {TRACK}; border-radius: 4px; min-width: 32px; }}

/* ---------------- 其它 ---------------- */
QCheckBox {{ color: {TEXT_DIM}; font-size: 12.5px; spacing: 8px; }}
QCheckBox::indicator {{
    width: 16px; height: 16px; border-radius: 4px;
    border: 1px solid {BORDER_HI}; background: {FIELD_BG};
}}
QCheckBox::indicator:checked {{
    background: {ACCENT_DEEP}; border-color: {ACCENT_DEEP};
}}
QSlider::groove:horizontal {{
    height: 4px; background: {TRACK}; border-radius: 2px;
}}
QSlider::sub-page:horizontal {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {ACCENT_DEEP}, stop:1 {VIOLET_SOFT});
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    width: 14px; height: 14px; margin: -6px 0; border-radius: 7px;
    background: {HANDLE}; border: 2px solid {ACCENT_DEEP};
}}
QSlider::handle:horizontal:hover {{ border-color: {ACCENT}; }}
QMenu {{
    background: {CARD_HI}; border: 1px solid {BORDER_HI}; border-radius: 10px; padding: 6px;
}}
QMenu::item {{ padding: 7px 22px 7px 14px; border-radius: 6px; color: {TEXT_DIM}; }}
QMenu::item:selected {{ background: {SEL_BG}; color: {TEXT}; }}
QProgressBar {{
    background: {TRACK}; border: none; border-radius: 3px; height: 6px; text-align: center;
}}
QProgressBar::chunk {{
    border-radius: 3px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {ACCENT_DEEP}, stop:1 {VIOLET_SOFT});
}}
QSplitter::handle {{ background: transparent; }}
"""


def paint_card_bg(p: QPainter, rect: QRectF, radius=RADIUS, hover=0.0, accent=None):
    """卡片背景：主题渐变 + 顶部高光 + 可选强调描边"""
    g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    c_top = QColor(CARD_TOP_HI if hover > 0.01 else CARD_TOP)
    c_bot = QColor(CARD_BOTTOM_HI if hover > 0.01 else CARD_BOTTOM)
    if CARD_ALPHA < 255:
        c_top.setAlpha(CARD_ALPHA)
        c_bot.setAlpha(CARD_ALPHA)
    g.setColorAt(0.0, c_top)
    g.setColorAt(1.0, c_bot)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(g)
    p.drawRoundedRect(rect, radius, radius)

    # 边框
    border = QColor(BORDER)
    if accent is not None:
        border = QColor(accent)
        border.setAlpha(110)
    elif hover > 0.01:
        border = QColor(BORDER_HI)
        border.setAlpha(int(160 + 60 * hover))
    pen = QPen(border, 1)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)

    # 顶部渐隐高光（浅色主题下更弱，避免发灰）
    hl = QLinearGradient(rect.topLeft(), QPointF(rect.left(), rect.top() + 46))
    hl.setColorAt(0.0, QColor(255, 255, 255, 8 if is_light() else 10))
    hl.setColorAt(1.0, QColor(255, 255, 255, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(hl)
    p.drawRoundedRect(QRectF(rect.left() + 1, rect.top() + 1, rect.width() - 2, 46), radius, radius)