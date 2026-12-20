"""Thème visuel : accent rose, cartes arrondies, clair et sombre."""
from __future__ import annotations

import tempfile
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPalette, QPen, QPixmap

ACCENT = "#FF4F9D"

CLAIR = {
    "nom": "clair",
    "fond": "#FAF6F8",
    "carte": "#FFFFFF",
    "bordure": "#EEE2E8",
    "bordure_forte": "#D9C6D0",
    "champ": "#FFFFFF",
    "texte": "#2A1F26",
    "discret": "#8A7681",
    "accent": ACCENT,
    "accent_hover": "#F23A8F",
    "accent_press": "#D92A7B",
    "accent_soft": "#FFE4F0",
    "ok": "#1E8E4E",
    "ok_fond": "#E1F5E9",
    "att": "#B26A00",
    "att_fond": "#FFF1D6",
}

SOMBRE = {
    "nom": "sombre",
    "fond": "#1B1519",
    "carte": "#261F25",
    "bordure": "#3A2F37",
    "bordure_forte": "#54464F",
    "champ": "#1F191D",
    "texte": "#F4ECF0",
    "discret": "#A794A0",
    "accent": "#FF5CA8",
    "accent_hover": "#FF74B6",
    "accent_press": "#E5408F",
    "accent_soft": "#4A2238",
    "ok": "#5DD68A",
    "ok_fond": "#1F3A2B",
    "att": "#FFC266",
    "att_fond": "#3F3016",
}

_etat = {"sombre": False}


def est_sombre() -> bool:
    return _etat["sombre"]


def couleurs() -> dict:
    return SOMBRE if _etat["sombre"] else CLAIR


def detecter_sombre(app) -> bool:
    try:
        schema = app.styleHints().colorScheme()
        if schema == Qt.ColorScheme.Dark:
            return True
        if schema == Qt.ColorScheme.Light:
            return False
    except Exception:
        pass
    return False


def preparer(app, force: str | None = None) -> None:
    """Style Fusion + palette rose, selon le thème clair/sombre du Mac."""
    _etat["sombre"] = detecter_sombre(app) if force is None else force == "sombre"
    c = couleurs()
    if app.style().objectName().lower() != "fusion":
        app.setStyle("Fusion")
    pal = QPalette()
    roles = {
        QPalette.ColorRole.Window: c["fond"],
        QPalette.ColorRole.WindowText: c["texte"],
        QPalette.ColorRole.Base: c["champ"],
        QPalette.ColorRole.AlternateBase: c["carte"],
        QPalette.ColorRole.Text: c["texte"],
        QPalette.ColorRole.Button: c["carte"],
        QPalette.ColorRole.ButtonText: c["texte"],
        QPalette.ColorRole.ToolTipBase: c["carte"],
        QPalette.ColorRole.ToolTipText: c["texte"],
        QPalette.ColorRole.Highlight: c["accent"],
        QPalette.ColorRole.HighlightedText: "#FFFFFF",
        QPalette.ColorRole.PlaceholderText: c["discret"],
        QPalette.ColorRole.Mid: c["bordure_forte"],
        QPalette.ColorRole.Link: c["accent"],
    }
    for role, valeur in roles.items():
        pal.setColor(role, QColor(valeur))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText, QPalette.ColorRole.WindowText):
        pal.setColor(QPalette.ColorGroup.Disabled, role, QColor(c["discret"]))
    app.setPalette(pal)


def _icones() -> tuple:
    """Dessine la coche et le chevron utilisés par la feuille de style."""
    c = couleurs()
    dossier = Path(tempfile.gettempdir()) / "dictee-theme"
    dossier.mkdir(parents=True, exist_ok=True)
    nom = c["nom"]
    chemins = {}
    for sorte in ("check", "chevron"):
        for ratio in (1, 2):
            taille = (18 if sorte == "check" else 12) * ratio
            pm = QPixmap(taille, taille)
            pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.scale(ratio, ratio)
            if sorte == "check":
                stylo = QPen(QColor("#FFFFFF"), 2.2)
                pts = [(4.8, 9.4), (7.8, 12.4), (13.2, 6.0)]
            else:
                stylo = QPen(QColor(c["discret"]), 1.8)
                pts = [(2.5, 4.2), (6.0, 7.8), (9.5, 4.2)]
            stylo.setCapStyle(Qt.PenCapStyle.RoundCap)
            stylo.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(stylo)
            from PySide6.QtCore import QPointF

            p.drawPolyline([QPointF(x, y) for x, y in pts])
            p.end()
            suffixe = "@2x" if ratio == 2 else ""
            chemin = dossier / f"{sorte}-{nom}{suffixe}.png"
            pm.save(str(chemin))
            if ratio == 1:
                chemins[sorte] = str(chemin).replace("\\", "/")
    return chemins["check"], chemins["chevron"]


def feuille() -> str:
    c = couleurs()
    check, chevron = _icones()
    return f"""
QDialog {{ background: {c['fond']}; }}
QWidget {{ color: {c['texte']}; font-size: 13px; }}
QLabel {{ background: transparent; }}
QLabel#discret {{ color: {c['discret']}; }}
QLabel#titrePage {{ font-size: 25px; font-weight: 700; }}
QLabel#titreApp {{ font-size: 21px; font-weight: 700; }}
QLabel#sectionTitre {{ font-size: 14px; font-weight: 700; }}

QFrame#carte {{ background: {c['carte']}; border: 1px solid {c['bordure']}; border-radius: 14px; }}
QFrame#carte QLabel {{ background: transparent; }}

QPushButton {{ background: {c['carte']}; border: 1px solid {c['bordure_forte']}; border-radius: 9px;
              padding: 7px 16px; }}
QPushButton:hover {{ border-color: {c['accent']}; color: {c['accent']}; }}
QPushButton:pressed {{ background: {c['accent_soft']}; }}
QPushButton:disabled {{ color: {c['discret']}; border-color: {c['bordure']}; }}
QPushButton#petit {{ padding: 5px 12px; }}
QPushButton#primaire {{ background: {c['accent']}; border: 1px solid {c['accent']}; color: #FFFFFF;
                       font-weight: 600; padding: 8px 24px; }}
QPushButton#primaire:hover {{ background: {c['accent_hover']}; border-color: {c['accent_hover']}; color: #FFFFFF; }}
QPushButton#primaire:pressed {{ background: {c['accent_press']}; border-color: {c['accent_press']}; }}
QPushButton#plat {{ background: transparent; border: none; color: {c['discret']}; padding: 8px 12px; }}
QPushButton#plat:hover {{ color: {c['accent']}; }}
QPushButton#plat:disabled {{ color: {c['bordure_forte']}; }}

QComboBox {{ background: {c['champ']}; border: 1px solid {c['bordure_forte']}; border-radius: 9px;
            padding: 7px 12px; }}
QComboBox:hover, QComboBox:focus, QComboBox:on {{ border-color: {c['accent']}; }}
QComboBox::drop-down {{ border: none; width: 28px; }}
QComboBox::down-arrow {{ image: url({chevron}); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{ background: {c['carte']}; border: 1px solid {c['bordure_forte']};
            selection-background-color: {c['accent']}; selection-color: #FFFFFF; outline: 0; padding: 4px; }}

QPlainTextEdit, QTextEdit {{ background: {c['champ']}; border: 1px solid {c['bordure_forte']}; border-radius: 10px;
            padding: 8px; selection-background-color: {c['accent']}; selection-color: #FFFFFF; }}
QPlainTextEdit:focus, QTextEdit:focus {{ border-color: {c['accent']}; }}

QCheckBox {{ spacing: 10px; background: transparent; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 6px; border: 1.5px solid {c['bordure_forte']};
            background: {c['champ']}; }}
QCheckBox::indicator:hover {{ border-color: {c['accent']}; }}
QCheckBox::indicator:checked {{ background: {c['accent']}; border-color: {c['accent']}; image: url({check}); }}
QCheckBox::indicator:disabled {{ background: {c['bordure']}; border-color: {c['bordure']}; }}

QTabWidget::pane {{ border: none; top: 8px; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{ background: transparent; padding: 8px 18px; margin-right: 4px; border-radius: 10px;
            color: {c['discret']}; font-weight: 600; }}
QTabBar::tab:selected {{ background: {c['accent_soft']}; color: {c['accent']}; }}
QTabBar::tab:hover:!selected {{ color: {c['texte']}; }}

QTableWidget {{ background: {c['champ']}; border: 1px solid {c['bordure_forte']}; border-radius: 10px;
            gridline-color: {c['bordure']}; selection-background-color: {c['accent_soft']};
            selection-color: {c['texte']}; }}
QTableWidget QLineEdit {{ background: {c['champ']}; border: 1px solid {c['accent']}; border-radius: 4px; }}
QHeaderView::section {{ background: {c['carte']}; border: none; border-bottom: 1px solid {c['bordure']};
            padding: 7px; color: {c['discret']}; font-weight: 600; }}
QTableCornerButton::section {{ background: {c['carte']}; border: none; }}

QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {c['bordure_forte']}; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
"""


def style_pastille(ton: str) -> str:
    c = couleurs()
    fond, texte = {
        "ok": (c["ok_fond"], c["ok"]),
        "attention": (c["att_fond"], c["att"]),
        "accent": (c["accent_soft"], c["accent"]),
        "neutre": (c["bordure"], c["discret"]),
    }[ton]
    return (
        f"QLabel {{ background: {fond}; color: {texte}; border-radius: 11px; "
        f"padding: 4px 12px; font-weight: 600; }}"
    )
