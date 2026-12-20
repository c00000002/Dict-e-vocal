"""Interface : logo, bulle à l'écran, icône de barre de menus, assistant et réglages."""
from __future__ import annotations

import math
import sys
from collections import deque

from PySide6.QtCore import QPointF, QPropertyAnimation, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QFontMetrics,
    QGuiApplication,
    QIcon,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

import dictee_config as config
import dictee_moteur as moteur_mod
import dictee_permissions as perms
import dictee_theme as theme

ROSE = QColor(255, 79, 157)
ROSE_CLAIR = QColor(255, 170, 210)


# ====================================================== petits outils macOS
def _fenetre_native(widget):
    try:
        import objc

        vue = objc.objc_object(c_void_p=int(widget.winId()))
        return vue.window()
    except Exception:
        return None


def regler_bulle_native(widget) -> None:
    """Bulle visible au-dessus de tout (même plein écran) et qui ne prend jamais le focus."""
    if sys.platform != "darwin":
        return
    fen = _fenetre_native(widget)
    if fen is None:
        return
    try:
        fen.setHidesOnDeactivate_(False)
        fen.setLevel_(25)                       # niveau « barre d'état »
        fen.setIgnoresMouseEvents_(True)
        fen.setCollectionBehavior_((1 << 0) | (1 << 4) | (1 << 8))   # tous les Spaces, plein écran
    except Exception:
        pass


def mode_accessoire() -> None:
    """Pas d'icône dans le Dock : l'app vit dans la barre de menus."""
    if sys.platform != "darwin":
        return
    try:
        from AppKit import NSApplication

        NSApplication.sharedApplication().setActivationPolicy_(1)
    except Exception:
        pass


def activer_app() -> None:
    if sys.platform != "darwin":
        return
    try:
        from AppKit import NSApplication

        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
    except Exception:
        pass


def afficher_fenetre(fenetre: QWidget) -> None:
    fenetre.show()
    fenetre.raise_()
    fenetre.activateWindow()
    activer_app()
    if sys.platform == "darwin":
        fen = _fenetre_native(fenetre)
        if fen is not None:
            try:
                fen.orderFrontRegardless()      # passe devant, même si l'app n'est pas active
            except Exception:
                pass


# ===================================================================== logo
def _dessiner_barres(p: QPainter, couleur: QColor, taille: float) -> None:
    """Cinq barres de son, dans un carré de côté `taille` (glyphe de la barre de menus)."""
    k = taille / 22.0
    p.save()
    p.scale(k, k)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(couleur)
    for i, h in enumerate((5.0, 9.5, 15.0, 9.5, 5.0)):
        p.drawRoundedRect(QRectF(1.6 + i * 4.2, 11.0 - h / 2, 2.6, h), 1.3, 1.3)
    p.restore()


def icone_barre(etat: str) -> QIcon:
    couleurs = {
        "recording": QColor(255, 79, 157),
        "transcribing": QColor(255, 159, 10),
        "loading": QColor(255, 159, 10),
        "error": QColor(255, 59, 48),
    }
    couleur = couleurs.get(etat)
    masque = couleur is None
    ratio = 2
    pm = QPixmap(22 * ratio, 22 * ratio)
    pm.setDevicePixelRatio(ratio)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    _dessiner_barres(p, QColor(0, 0, 0) if masque else couleur, 22)
    p.end()
    icone = QIcon(pm)
    if masque:
        icone.setIsMask(True)       # s'adapte au thème clair/sombre de la barre de menus
    return icone


def pixmap_icone_app(taille: int) -> QPixmap:
    """Logo : carré rose dégradé avec une onde sonore blanche."""
    pm = QPixmap(taille, taille)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = float(taille)
    rect = QRectF(s * 0.08, s * 0.08, s * 0.84, s * 0.84)
    rayon = rect.width() * 0.225

    # ombre douce
    p.setPen(Qt.PenStyle.NoPen)
    for decalage, alpha in ((0.026, 16), (0.017, 22), (0.009, 30)):
        p.setBrush(QColor(140, 10, 70, alpha))
        p.drawRoundedRect(rect.translated(0, s * decalage), rayon, rayon)

    # fond dégradé
    fond = QLinearGradient(rect.topLeft(), rect.bottomRight())
    fond.setColorAt(0.0, QColor(255, 140, 196))
    fond.setColorAt(0.5, QColor(255, 79, 157))
    fond.setColorAt(1.0, QColor(212, 28, 118))
    p.setBrush(fond)
    p.drawRoundedRect(rect, rayon, rayon)

    # reflet en haut
    reflet = QLinearGradient(rect.topLeft(), QPointF(rect.left(), rect.top() + rect.height() * 0.6))
    reflet.setColorAt(0.0, QColor(255, 255, 255, 80))
    reflet.setColorAt(1.0, QColor(255, 255, 255, 0))
    p.setBrush(reflet)
    p.drawRoundedRect(rect, rayon, rayon)

    # onde sonore
    largeur, ecart = s * 0.075, s * 0.043
    hauteurs = (0.20, 0.36, 0.54, 0.36, 0.20)
    total = 5 * largeur + 4 * ecart
    x0 = (s - total) / 2
    for dy, couleur in ((s * 0.012, QColor(150, 10, 80, 70)), (0.0, QColor(255, 255, 255))):
        p.setBrush(couleur)
        for i, h in enumerate(hauteurs):
            hb = s * h
            p.drawRoundedRect(QRectF(x0 + i * (largeur + ecart), s / 2 - hb / 2 + dy, largeur, hb),
                              largeur / 2, largeur / 2)
    p.end()
    return pm


def logo(taille: int) -> QPixmap:
    """Logo net sur écran Retina."""
    pm = pixmap_icone_app(taille * 2)
    pm.setDevicePixelRatio(2)
    return pm


# ===================================================================== bulle
class Bulle(QWidget):
    """Petite pastille toujours visible pendant la dictée."""

    LARGEUR = 250
    HAUTEUR = 54

    def __init__(self, cfg: dict):
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.NoDropShadowWindowHint,
        )
        self.cfg = cfg
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFixedSize(self.LARGEUR, self.HAUTEUR)
        self._mode = "ecoute"
        self._texte = ""
        self._niveaux = deque([0.0] * 14, maxlen=14)
        self._cible = 0.0
        self._lisse = 0.0
        self._phase = 0.0
        self._cache = False

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)

        self._fondu = QPropertyAnimation(self, b"windowOpacity", self)
        self._fondu.finished.connect(self._fin_fondu)

        self._minuteur_message = QTimer(self)
        self._minuteur_message.setSingleShot(True)
        self._minuteur_message.timeout.connect(self.cacher)

    # ------------------------------------------------------------- API
    def montrer_ecoute(self) -> None:
        self._afficher("ecoute", "Écoute…")

    def montrer_transcription(self) -> None:
        self._afficher("transcription", "Je transcris…")

    def montrer_message(self, texte: str, duree_ms: int = 1800, position: str | None = None) -> None:
        self._afficher("message", texte, position)
        self._minuteur_message.start(duree_ms)

    def sur_niveau(self, rms: float) -> None:
        v = min(1.0, math.sqrt(max(rms, 0.0)) * 2.4)
        self._cible = max(self._cible, v)

    def cacher(self) -> None:
        if not self.isVisible():
            return
        self._cache = True
        self._lancer_fondu(0.0, 180)

    # ---------------------------------------------------------- interne
    def _afficher(self, mode: str, texte: str, position: str | None = None) -> None:
        self._mode = mode
        self._texte = texte
        self._minuteur_message.stop()
        self._positionner(position)
        self._cache = False
        if not self.isVisible():
            self.setWindowOpacity(0.0)
            self.show()
            self._timer.start()
        regler_bulle_native(self)
        self._lancer_fondu(1.0, 120)
        self.update()

    def _lancer_fondu(self, cible: float, duree: int) -> None:
        self._fondu.stop()
        self._fondu.setDuration(duree)
        self._fondu.setStartValue(self.windowOpacity())
        self._fondu.setEndValue(cible)
        self._fondu.start()

    def _fin_fondu(self) -> None:
        if self._cache:
            self.hide()
            self._timer.stop()

    def _positionner(self, position: str | None = None) -> None:
        pos = position or self.cfg.get("overlay_position", "bottom-center")
        ecran = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        g = ecran.availableGeometry()
        vertical, _, horizontal = pos.partition("-")
        x = g.center().x() - self.width() // 2
        if horizontal == "right":
            x = g.right() - self.width() - 24
        elif horizontal == "left":
            x = g.left() + 24
        y = g.top() + 24 if vertical == "top" else g.bottom() - self.height() - 40
        self.move(x, y)

    def _tick(self) -> None:
        self._phase += 0.22
        if self._mode == "ecoute":
            self._lisse = max(self._cible, self._lisse * 0.72)
            self._niveaux.append(self._lisse)
            self._cible *= 0.5
        self.update()

    def paintEvent(self, _evenement) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        h = float(self.height())
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(QColor(255, 110, 175, 90), 1.2))
        p.setBrush(QColor(28, 20, 26, 238))
        p.drawRoundedRect(r, h / 2, h / 2)

        # pastille rose qui pulse
        if self._mode == "ecoute":
            alpha = int(175 + 80 * math.sin(self._phase * 1.6))
            couleur = QColor(255, 79, 157, alpha)
            halo = QColor(255, 79, 157, int(30 + 25 * math.sin(self._phase * 1.6)))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(halo)
            p.drawEllipse(QPointF(28, h / 2), 11, 11)
        elif self._mode == "transcription":
            couleur = QColor(255, 184, 77)
        else:
            couleur = QColor(255, 190, 220)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(couleur)
        p.drawEllipse(QPointF(28, h / 2), 6.5, 6.5)

        degrade = QLinearGradient(0, h * 0.12, 0, h * 0.88)
        degrade.setColorAt(0.0, ROSE_CLAIR)
        degrade.setColorAt(1.0, ROSE)
        p.setBrush(degrade)
        if self._mode == "ecoute":
            for i, v in enumerate(self._niveaux):
                hb = max(4.0, v * 28.0)
                p.drawRoundedRect(QRectF(48 + i * 7, h / 2 - hb / 2, 4, hb), 2, 2)
            zone_texte = QRectF(158, 0, self.width() - 168, h)
        elif self._mode == "transcription":
            for i in range(5):
                rayon = 3.0 + 2.0 * math.sin(self._phase - i * 0.8)
                p.drawEllipse(QPointF(54 + i * 18, h / 2), rayon, rayon)
            zone_texte = QRectF(158, 0, self.width() - 168, h)
        else:
            zone_texte = QRectF(48, 0, self.width() - 60, h)

        police = QFont(self.font())
        police.setPointSizeF(12.5)
        police.setWeight(QFont.Weight.Medium)
        p.setFont(police)
        p.setPen(QColor(255, 255, 255, 240))
        texte = QFontMetrics(police).elidedText(
            self._texte, Qt.TextElideMode.ElideRight, int(zone_texte.width())
        )
        p.drawText(zone_texte, int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), texte)
        p.end()


# ============================================================ petits widgets
def suffixe_debug() -> str:
    if perms.simulation_active():
        return f" — DEBUG (autorisations : {perms.mode_simulation()})"
    return ""


def titre_page(contenu: str) -> QLabel:
    lab = QLabel(contenu)
    lab.setObjectName("titrePage")
    lab.setWordWrap(True)
    return lab


def texte(contenu: str, discret: bool = False) -> QLabel:
    lab = QLabel(contenu)
    lab.setWordWrap(True)
    lab.setTextFormat(Qt.TextFormat.RichText)
    lab.setOpenExternalLinks(True)
    if discret:
        lab.setObjectName("discret")
    return lab


def section(contenu: str, aide: str = "") -> QWidget:
    w = QWidget()
    l = QVBoxLayout(w)
    l.setContentsMargins(0, 0, 0, 0)
    l.setSpacing(2)
    t = QLabel(contenu)
    t.setObjectName("sectionTitre")
    l.addWidget(t)
    if aide:
        l.addWidget(texte(aide, discret=True))
    return w


def carte(marges: int = 16):
    """Cadre arrondi blanc (ou sombre) ; renvoie (cadre, mise en page)."""
    cadre = QFrame()
    cadre.setObjectName("carte")
    lay = QVBoxLayout(cadre)
    lay.setContentsMargins(marges, marges, marges, marges)
    lay.setSpacing(10)
    return cadre, lay


def bouton(libelle: str, nom: str = "") -> QPushButton:
    b = QPushButton(libelle)
    if nom:
        b.setObjectName(nom)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    return b


def entete(sous_titre: str, taille_logo: int = 52, titre: str = "Dictée") -> QHBoxLayout:
    ligne = QHBoxLayout()
    ligne.setSpacing(14)
    lg = QLabel()
    lg.setPixmap(logo(taille_logo))
    lg.setFixedSize(taille_logo, taille_logo)
    ligne.addWidget(lg)
    bloc = QVBoxLayout()
    bloc.setSpacing(0)
    t = QLabel(titre)
    t.setObjectName("titreApp")
    bloc.addWidget(t)
    bloc.addWidget(texte(sous_titre, discret=True))
    ligne.addLayout(bloc, 1)
    return ligne


class Etapes(QWidget):
    """Pastilles de progression de l'assistant."""

    def __init__(self, total: int):
        super().__init__()
        self._n = total
        self._i = 0
        self.setFixedHeight(10)

    def definir(self, i: int) -> None:
        self._i = i
        self.update()

    def paintEvent(self, _evenement) -> None:
        c = theme.couleurs()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        x = 0.0
        for k in range(self._n):
            if k == self._i:
                largeur, couleur = 30.0, QColor(c["accent"])
            elif k < self._i:
                largeur, couleur = 10.0, QColor(c["accent"])
                couleur.setAlpha(130)
            else:
                largeur, couleur = 10.0, QColor(c["bordure_forte"])
            p.setBrush(couleur)
            p.drawRoundedRect(QRectF(x, 1, largeur, 8), 4, 4)
            x += largeur + 6
        p.end()


class NiveauMicro(QWidget):
    """Barre qui montre le volume capté par le micro."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(14)
        self._v = 0.0

    def definir(self, rms: float) -> None:
        v = min(1.0, math.sqrt(max(rms, 0.0)) * 2.4)
        self._v = max(v, self._v * 0.8)
        self.update()

    def paintEvent(self, _evenement) -> None:
        c = theme.couleurs()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(c["bordure"]))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        if self._v > 0.01:
            largeur = max(r.height(), r.width() * self._v)
            plein = QRectF(r.left(), r.top(), largeur, r.height())
            degrade = QLinearGradient(plein.left(), 0, plein.right(), 0)
            degrade.setColorAt(0.0, ROSE_CLAIR)
            degrade.setColorAt(1.0, QColor(c["accent"]))
            p.setBrush(degrade)
            p.drawRoundedRect(plein, r.height() / 2, r.height() / 2)
        p.end()


class TestMicro:
    """Ouvre le micro choisi pour afficher son volume (sans rien enregistrer)."""

    def __init__(self):
        self.flux = None
        self.niveau = 0.0

    def demarrer(self, nom: str):
        self.arreter()
        try:
            import sounddevice as sd

            self.flux = sd.InputStream(
                device=moteur_mod.indice_micro(nom),
                channels=1,
                dtype="float32",
                blocksize=1024,
                callback=self._cb,
            )
            self.flux.start()
            return None
        except Exception as e:
            self.flux = None
            return str(e)

    def _cb(self, indata, frames, temps, statut) -> None:
        self.niveau = float((indata ** 2).mean() ** 0.5)

    def arreter(self) -> None:
        flux, self.flux = self.flux, None
        self.niveau = 0.0
        if flux is not None:
            try:
                flux.stop()
                flux.close()
            except Exception:
                pass


def combo_depuis(liste: list, courant: str) -> QComboBox:
    combo = QComboBox()
    for ident, libelle in liste:
        combo.addItem(libelle, ident)
    idx = combo.findData(courant)
    if idx >= 0:
        combo.setCurrentIndex(idx)
    return combo


def combo_micros(courant: str) -> QComboBox:
    combo = QComboBox()
    combo.addItem("Micro par défaut du Mac", "")
    for nom in moteur_mod.lister_micros():
        combo.addItem(nom, nom)
    idx = combo.findData(courant)
    if idx >= 0:
        combo.setCurrentIndex(idx)
    return combo


def ligne_formulaire(grille: QGridLayout, rang: int, nom: str, champ: QWidget) -> None:
    grille.addWidget(texte(nom), rang, 0)
    grille.addWidget(champ, rang, 1)


# ======================================================== autorisations macOS
class PanneauAutorisations(QWidget):
    redemarrer = Signal()

    LIGNES = [
        ("micro", "🎙️", "Microphone", "Pour entendre ta voix.",
         perms.statut_micro, perms.demander_micro),
        ("accessibilite", "⌨️", "Accessibilité", "Pour coller le texte là où est ton curseur.",
         perms.statut_accessibilite, perms.demander_accessibilite),
        ("entree", "👆", "Surveillance de l'entrée", "Pour détecter la touche que tu maintiens.",
         perms.statut_entree, perms.demander_entree),
    ]

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(texte(
            "macOS demande lui-même ton accord : aucune app ne peut l'accepter à ta place. "
            "Clique sur <b>Autoriser</b> ; si rien ne s'affiche, <b>Réglages</b> ouvre la bonne page, "
            f"où tu actives <b>{perms.nom_app_a_autoriser()}</b>."
        ))
        self._statuts = {}
        self._dernier = {}
        for cle, icone, nom, desc, _statut, demander in self.LIGNES:
            cadre, cl = carte(12)
            cl.setSpacing(0)
            ligne = QHBoxLayout()
            ligne.setSpacing(12)
            pic = QLabel(icone)
            pic.setStyleSheet("font-size: 22px;")
            ligne.addWidget(pic)
            bloc = QVBoxLayout()
            bloc.setSpacing(0)
            t = QLabel(nom)
            t.setObjectName("sectionTitre")
            bloc.addWidget(t)
            bloc.addWidget(texte(desc, discret=True))
            ligne.addLayout(bloc, 1)
            etiquette = QLabel()
            self._statuts[cle] = etiquette
            ligne.addWidget(etiquette)
            b1 = bouton("Autoriser", "petit")
            b1.clicked.connect(lambda _=False, f=demander: f())
            b2 = bouton("Réglages", "petit")
            b2.clicked.connect(lambda _=False, c=cle: perms.ouvrir_reglages(c))
            ligne.addWidget(b1)
            ligne.addWidget(b2)
            cl.addLayout(ligne)
            lay.addWidget(cadre)
        self.bilan = QLabel()
        bas = QHBoxLayout()
        bas.addWidget(self.bilan)
        bas.addStretch(1)
        lay.addLayout(bas)
        lay.addWidget(texte(
            "Après avoir accordé « Surveillance de l'entrée », macOS demande parfois de "
            "relancer l'app pour la prendre en compte.", discret=True))
        redem = bouton("Redémarrer Dictée", "plat")
        redem.clicked.connect(self.redemarrer.emit)
        ligne = QHBoxLayout()
        ligne.addWidget(redem)
        ligne.addStretch(1)
        lay.addLayout(ligne)
        lay.addStretch(1)
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self.rafraichir)
        self.rafraichir()

    def showEvent(self, e) -> None:
        self.rafraichir()
        self._timer.start()
        super().showEvent(e)

    def hideEvent(self, e) -> None:
        self._timer.stop()
        super().hideEvent(e)

    def _pastille(self, label: QLabel, texte_: str, ton: str) -> None:
        cle = (texte_, ton, theme.couleurs()["nom"])
        if self._dernier.get(id(label)) != cle:
            self._dernier[id(label)] = cle
            label.setText(texte_)
            label.setStyleSheet(theme.style_pastille(ton))

    def rafraichir(self) -> None:
        manque = False
        inconnu = False
        for cle, _ico, _nom, _desc, statut, _demander in self.LIGNES:
            s = statut()
            if s is True:
                self._pastille(self._statuts[cle], "✓ Autorisé", "ok")
            elif s is False:
                self._pastille(self._statuts[cle], "À autoriser", "accent")
                manque = True
            else:
                self._pastille(self._statuts[cle], "À vérifier", "attention")
                inconnu = True
        if manque:
            self._pastille(self.bilan, "Il manque une autorisation", "accent")
        elif inconnu:
            self._pastille(self.bilan, "Impossible de vérifier : essaie la dictée", "attention")
        else:
            self._pastille(self.bilan, "✓ Tout est prêt", "ok")


# ================================================================= assistant
class Assistant(QDialog):
    """Fenêtre du premier lancement : micro, autorisations, touche, démarrage."""

    redemarrer = Signal()

    def __init__(self, cfg: dict, moteur, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.moteur = moteur
        self.setWindowTitle("Dictée" + suffixe_debug())
        self.setMinimumSize(660, 640)
        self._test_micro = TestMicro()
        self._chrono = QTimer(self)
        self._chrono.setInterval(50)
        self._chrono.timeout.connect(self._maj_niveau)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(30, 26, 30, 22)
        lay.setSpacing(16)
        lay.addLayout(entete("Ta voix, ton texte — sur ton Mac."))
        self.etapes = Etapes(5)
        lay.addWidget(self.etapes)
        self.pile = QStackedWidget()
        for page in (
            self._page_bienvenue(),
            self._page_micro(),
            self._page_autorisations(),
            self._page_touche(),
            self._page_fin(),
        ):
            self.pile.addWidget(page)
        lay.addWidget(self.pile, 1)

        nav = QHBoxLayout()
        self.btn_prec = bouton("Précédent", "plat")
        self.btn_prec.clicked.connect(lambda: self.aller(self.pile.currentIndex() - 1))
        self.btn_suiv = bouton("Suivant", "primaire")
        self.btn_suiv.setDefault(True)
        self.btn_suiv.clicked.connect(self._suivant)
        nav.addWidget(self.btn_prec)
        nav.addStretch(1)
        nav.addWidget(self.btn_suiv)
        lay.addLayout(nav)

        self.moteur.etat.connect(self._maj_etat)
        self._maj_etat(self.moteur.etat_courant)
        self.aller(0)

    def showEvent(self, e) -> None:
        self.setStyleSheet(theme.feuille())
        super().showEvent(e)

    # --------------------------------------------------------------- pages
    def _page(self):
        page = QWidget()
        l = QVBoxLayout(page)
        l.setContentsMargins(0, 0, 0, 0)
        l.setSpacing(14)
        return page, l

    def _page_bienvenue(self) -> QWidget:
        page, l = self._page()
        l.addWidget(titre_page("Bienvenue 🌸"))
        l.addWidget(texte(
            "Maintiens une touche, parle, relâche : ton texte s'écrit là où est ton curseur."))
        cadre, cl = carte(18)
        cl.setSpacing(16)
        for emoji, nom, desc in (
            ("🎙️", "Dictée partout", "Mails, notes, chat, code… dans n'importe quelle app."),
            ("🔒", "100 % sur ton Mac", "La voix est transcrite localement : rien n'est envoyé sur internet."),
            ("📖", "Ton dictionnaire", "Apprends à l'app tes noms propres et tes mots à toi."),
        ):
            ligne = QHBoxLayout()
            ligne.setSpacing(14)
            pic = QLabel(emoji)
            pic.setStyleSheet("font-size: 26px;")
            pic.setFixedWidth(36)
            ligne.addWidget(pic)
            bloc = QVBoxLayout()
            bloc.setSpacing(0)
            t = QLabel(nom)
            t.setObjectName("sectionTitre")
            bloc.addWidget(t)
            bloc.addWidget(texte(desc, discret=True))
            ligne.addLayout(bloc, 1)
            cl.addLayout(ligne)
        l.addWidget(cadre)
        l.addWidget(texte(
            "Au tout premier lancement, le modèle de reconnaissance se télécharge "
            "(environ 500 Mo) : quelques minutes peuvent être nécessaires.", discret=True))
        l.addStretch(1)
        return page

    def _page_micro(self) -> QWidget:
        page, l = self._page()
        l.addWidget(titre_page("Choisis ton micro"))
        l.addWidget(texte(
            "Sélectionne le micro à utiliser, puis parle : la barre rose doit bouger. "
            "macOS peut te demander l'accès au micro à ce moment-là : accepte."))
        cadre, cl = carte(18)
        self.combo_micro = combo_micros(self.cfg.get("mic", ""))
        self.combo_micro.currentIndexChanged.connect(self._micro_change)
        cl.addWidget(self.combo_micro)
        self.barre = NiveauMicro()
        cl.addWidget(self.barre)
        self.lbl_micro = texte("", discret=True)
        cl.addWidget(self.lbl_micro)
        l.addWidget(cadre)
        l.addStretch(1)
        return page

    def _page_autorisations(self) -> QWidget:
        page, l = self._page()
        l.addWidget(titre_page("Les autorisations"))
        self.panneau = PanneauAutorisations()
        self.panneau.redemarrer.connect(self.redemarrer.emit)
        l.addWidget(self.panneau, 1)
        return page

    def _page_touche(self) -> QWidget:
        page, l = self._page()
        l.addWidget(titre_page("Ta touche, et un essai"))
        cadre, cl = carte(18)
        grille = QGridLayout()
        grille.setColumnStretch(1, 1)
        grille.setHorizontalSpacing(14)
        grille.setVerticalSpacing(10)
        self.combo_touche = combo_depuis(config.TOUCHES, self.cfg.get("hotkey", "alt_r"))
        self.combo_touche.currentIndexChanged.connect(self._touche_change)
        self.combo_langue = combo_depuis(config.LANGUES, self.cfg.get("language", "fr"))
        self.combo_langue.currentIndexChanged.connect(self._langue_change)
        ligne_formulaire(grille, 0, "Touche à maintenir", self.combo_touche)
        ligne_formulaire(grille, 1, "Langue", self.combo_langue)
        cl.addLayout(grille)
        l.addWidget(cadre)
        self.lbl_etat = QLabel()
        bas = QHBoxLayout()
        bas.addWidget(self.lbl_etat)
        bas.addStretch(1)
        l.addLayout(bas)
        self.zone_test = QTextEdit()
        self.zone_test.setPlaceholderText(
            "Clique ici, maintiens ta touche, parle, relâche : le texte doit apparaître ici."
        )
        l.addWidget(self.zone_test, 1)
        self.lbl_ecouteur = texte("")
        l.addWidget(self.lbl_ecouteur)
        return page

    def _page_fin(self) -> QWidget:
        page, l = self._page()
        l.addWidget(titre_page("Tout est prêt ✨"))
        l.addWidget(texte(
            "Dictée vit désormais dans la <b>barre de menus</b> (l'icône d'onde sonore en haut "
            "à droite). Une petite bulle rose s'affiche à l'écran pendant que tu dictes. "
            "Tous les réglages et ton <b>dictionnaire</b> sont dans le menu de cette icône."))
        cadre, cl = carte(18)
        self.case_auto = QCheckBox("Lancer Dictée au démarrage du Mac")
        if config.autostart_possible():
            self.case_auto.setChecked(True)
        else:
            self.case_auto.setChecked(config.autostart_actif())
            self.case_auto.setEnabled(False)
            self.case_auto.setToolTip("Disponible dans l'app installée (.dmg).")
        cl.addWidget(self.case_auto)
        if not config.autostart_possible():
            cl.addWidget(texte(
                "Cette option sera disponible dans l'app installée depuis le .dmg.", discret=True))
        l.addWidget(cadre)
        l.addStretch(1)
        return page

    # ----------------------------------------------------------- navigation
    def _suivant(self) -> None:
        if self.pile.currentIndex() >= self.pile.count() - 1:
            self._terminer()
        else:
            self.aller(self.pile.currentIndex() + 1)

    def aller(self, i: int) -> None:
        i = max(0, min(i, self.pile.count() - 1))
        self.pile.setCurrentIndex(i)
        self.etapes.definir(i)
        self.btn_prec.setEnabled(i > 0)
        self.btn_suiv.setText("Terminer" if i == self.pile.count() - 1 else "Suivant")
        if i == 1:
            self._demarrer_test_micro()
        else:
            self._arreter_test_micro()
        if i == 3:
            self.moteur.demarrer_ecouteur()
            self.zone_test.setFocus()

    def _terminer(self) -> None:
        if self.case_auto.isEnabled():
            config.autostart_regler(self.case_auto.isChecked())
        self.cfg["first_run_done"] = True
        config.sauver(self.cfg)
        self.accept()

    def closeEvent(self, e) -> None:
        self._arreter_test_micro()
        super().closeEvent(e)

    def done(self, code) -> None:
        self._arreter_test_micro()
        super().done(code)

    # ------------------------------------------------------------ réactions
    def _demarrer_test_micro(self) -> None:
        erreur = self._test_micro.demarrer(self.cfg.get("mic", ""))
        self.lbl_micro.setText(
            f"Micro inaccessible : {erreur}" if erreur else "Parle un peu : la barre doit bouger."
        )
        self._chrono.start()

    def _arreter_test_micro(self) -> None:
        self._chrono.stop()
        self._test_micro.arreter()
        self.barre.definir(0.0)

    def _maj_niveau(self) -> None:
        self.barre.definir(self._test_micro.niveau)

    def _micro_change(self) -> None:
        self.cfg["mic"] = self.combo_micro.currentData() or ""
        config.sauver(self.cfg)
        self._demarrer_test_micro()

    def _touche_change(self) -> None:
        self.cfg["hotkey"] = self.combo_touche.currentData()
        config.sauver(self.cfg)
        try:
            self.moteur.set_touche(self.cfg["hotkey"])
        except Exception:
            pass

    def _langue_change(self) -> None:
        self.cfg["language"] = self.combo_langue.currentData()
        config.sauver(self.cfg)

    def _maj_etat(self, etat: str) -> None:
        textes = {
            "loading": ("Chargement du modèle… (premier lancement : téléchargement)", "attention"),
            "idle": ("✓ Prêt : maintiens ta touche, parle, relâche", "ok"),
            "recording": ("J'écoute…", "accent"),
            "transcribing": ("Transcription…", "attention"),
            "error": ("Le modèle n'a pas pu se charger (connexion internet ?)", "accent"),
        }
        msg, ton = textes.get(etat, ("", "neutre"))
        self.lbl_etat.setText(msg)
        self.lbl_etat.setStyleSheet(theme.style_pastille(ton))

    def signaler_ecouteur_ko(self) -> None:
        self.lbl_ecouteur.setText(
            "⚠️ La touche ne peut pas être surveillée : vérifie « Accessibilité » et "
            "« Surveillance de l'entrée » (étape 3), puis clique sur « Redémarrer Dictée »."
        )


# ================================================================== réglages
class Reglages(QDialog):
    enregistre = Signal()
    redemarrer = Signal()

    def __init__(self, cfg: dict, moteur, apercu_bulle, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.moteur = moteur
        self._apercu = apercu_bulle
        self.setWindowTitle("Dictée — Réglages" + suffixe_debug())
        self.setMinimumSize(700, 680)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 20)
        lay.setSpacing(14)
        lay.addLayout(entete("Réglages", 44))
        self.onglets = QTabWidget()
        self.onglets.addTab(self._onglet_general(), "Général")
        self.onglets.addTab(self._onglet_dictionnaire(), "Dictionnaire")
        self.panneau = PanneauAutorisations()
        self.panneau.redemarrer.connect(self.redemarrer.emit)
        self.onglets.addTab(self.panneau, "Autorisations")
        lay.addWidget(self.onglets, 1)
        boutons = QHBoxLayout()
        boutons.addStretch(1)
        annuler = bouton("Annuler", "plat")
        annuler.clicked.connect(self.reject)
        ok = bouton("Enregistrer", "primaire")
        ok.setDefault(True)
        ok.clicked.connect(self._enregistrer)
        boutons.addWidget(annuler)
        boutons.addWidget(ok)
        lay.addLayout(boutons)

    def showEvent(self, e) -> None:
        self.setStyleSheet(theme.feuille())
        super().showEvent(e)

    def aller_onglet(self, i: int) -> None:
        self.onglets.setCurrentIndex(i)

    def recharger(self) -> None:
        """Remet les champs à jour avec la config (avant chaque ouverture)."""
        for combo, cle in (
            (self.combo_micro, "mic"), (self.combo_touche, "hotkey"), (self.combo_langue, "language"),
            (self.combo_modele, "model"), (self.combo_position, "overlay_position"),
        ):
            idx = combo.findData(self.cfg.get(cle, ""))
            if idx >= 0:
                combo.setCurrentIndex(idx)
        self.case_clip.setChecked(self.cfg.get("restore_clipboard", True))
        self.case_auto.setChecked(config.autostart_actif())
        self.txt_vocab.setPlainText("\n".join(self.cfg.get("vocabulary", [])))
        self.table.setRowCount(0)
        for r in self.cfg.get("replacements", []):
            self._ajouter_ligne(r["from"], r["to"])

    # ---------------------------------------------------------- onglets
    def _onglet_general(self) -> QWidget:
        w = QWidget()
        l = QVBoxLayout(w)
        l.setContentsMargins(0, 4, 0, 0)
        l.setSpacing(14)
        cadre, cl = carte(18)
        g = QGridLayout()
        g.setColumnStretch(1, 1)
        g.setHorizontalSpacing(16)
        g.setVerticalSpacing(12)
        self.combo_micro = combo_micros(self.cfg.get("mic", ""))
        self.combo_touche = combo_depuis(config.TOUCHES, self.cfg.get("hotkey", "alt_r"))
        self.combo_langue = combo_depuis(config.LANGUES, self.cfg.get("language", "fr"))
        self.combo_modele = combo_depuis(config.MODELES, self.cfg.get("model", "small"))
        self.combo_position = combo_depuis(config.POSITIONS, self.cfg.get("overlay_position", "bottom-center"))
        self.combo_position.currentIndexChanged.connect(
            lambda: self._apercu(self.combo_position.currentData())
        )
        for rang, (nom, champ) in enumerate([
            ("Micro", self.combo_micro),
            ("Touche à maintenir", self.combo_touche),
            ("Langue", self.combo_langue),
            ("Précision", self.combo_modele),
            ("Position de la bulle", self.combo_position),
        ]):
            ligne_formulaire(g, rang, nom, champ)
        cl.addLayout(g)
        cl.addWidget(texte(
            "Un modèle plus précis comprend mieux mais est plus lent ; changer de modèle "
            "peut déclencher un téléchargement.", discret=True))
        l.addWidget(cadre)

        cadre2, cl2 = carte(18)
        self.case_clip = QCheckBox("Remettre mon presse-papiers d'avant après avoir collé")
        self.case_clip.setChecked(self.cfg.get("restore_clipboard", True))
        cl2.addWidget(self.case_clip)
        self.case_auto = QCheckBox("Lancer Dictée au démarrage du Mac")
        self.case_auto.setChecked(config.autostart_actif())
        if not config.autostart_possible():
            self.case_auto.setEnabled(False)
            self.case_auto.setToolTip("Disponible dans l'app installée (.dmg).")
        cl2.addWidget(self.case_auto)
        l.addWidget(cadre2)
        l.addStretch(1)
        return w

    def _onglet_dictionnaire(self) -> QWidget:
        w = QWidget()
        l = QVBoxLayout(w)
        l.setContentsMargins(0, 4, 0, 0)
        l.setSpacing(8)
        l.addWidget(section(
            "Mots à mieux reconnaître",
            "Un mot par ligne : noms propres, marques, termes techniques…"))
        self.txt_vocab = QPlainTextEdit()
        self.txt_vocab.setPlainText("\n".join(self.cfg.get("vocabulary", [])))
        self.txt_vocab.setPlaceholderText("Claude\nKubernetes\nMon Entreprise")
        l.addWidget(self.txt_vocab, 1)
        l.addSpacing(6)
        l.addWidget(section(
            "Remplacements automatiques",
            "Quand Dictée écrit toujours un mot à ta place, remplace-le par le bon "
            "(mot entier, majuscules ignorées)."))
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Quand Dictée écrit…", "Écrire à la place…"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setDefaultSectionSize(34)
        for r in self.cfg.get("replacements", []):
            self._ajouter_ligne(r["from"], r["to"])
        l.addWidget(self.table, 1)
        boutons = QHBoxLayout()
        ajout = bouton("+ Ajouter", "petit")
        ajout.clicked.connect(lambda: self._ajouter_ligne("", "", editer=True))
        retrait = bouton("− Supprimer", "petit")
        retrait.clicked.connect(self._supprimer_ligne)
        boutons.addWidget(ajout)
        boutons.addWidget(retrait)
        boutons.addStretch(1)
        l.addLayout(boutons)
        return w

    def _ajouter_ligne(self, src: str, dst: str, editer: bool = False) -> None:
        rang = self.table.rowCount()
        self.table.insertRow(rang)
        self.table.setItem(rang, 0, QTableWidgetItem(src))
        self.table.setItem(rang, 1, QTableWidgetItem(dst))
        if editer:
            self.table.setCurrentCell(rang, 0)
            self.table.editItem(self.table.item(rang, 0))

    def _supprimer_ligne(self) -> None:
        for rang in sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True):
            self.table.removeRow(rang)

    # ------------------------------------------------------ enregistrement
    def lire_dictionnaire(self):
        vocab = []
        for ligne in self.txt_vocab.toPlainText().splitlines():
            mot = ligne.strip()
            if mot and mot not in vocab:
                vocab.append(mot)
        regles = []
        for rang in range(self.table.rowCount()):
            a = self.table.item(rang, 0)
            b = self.table.item(rang, 1)
            src = (a.text() if a else "").strip()
            if src:
                regles.append({"from": src, "to": b.text() if b else ""})
        return vocab, regles

    def _enregistrer(self) -> None:
        ancien_modele = self.cfg.get("model")
        self.cfg["mic"] = self.combo_micro.currentData() or ""
        self.cfg["hotkey"] = self.combo_touche.currentData()
        self.cfg["language"] = self.combo_langue.currentData()
        self.cfg["model"] = self.combo_modele.currentData()
        self.cfg["overlay_position"] = self.combo_position.currentData()
        self.cfg["restore_clipboard"] = self.case_clip.isChecked()
        self.cfg["vocabulary"], self.cfg["replacements"] = self.lire_dictionnaire()
        config.sauver(self.cfg)
        if self.case_auto.isEnabled():
            config.autostart_regler(self.case_auto.isChecked())
        try:
            self.moteur.set_touche(self.cfg["hotkey"])
        except Exception:
            pass
        if self.cfg["model"] != ancien_modele:
            self.moteur.charger_modele()
        self.enregistre.emit()
        self.accept()
