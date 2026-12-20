"""Dictée vocale locale pour Mac : point d'entrée de l'application."""
from __future__ import annotations

import faulthandler
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QLockFile, QTimer
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

import dictee_config as config
import dictee_permissions as perms
import dictee_theme as theme
import dictee_ui as ui
from dictee_moteur import Moteur

NOM_AFFICHE = "Dictée"


def main() -> int:
    if getattr(sys, "frozen", False):
        # App installée : pas de Terminal, donc on écrit un journal dans
        # ~/Library/Application Support/Dictee/dictee.log
        try:
            dossier = config.dossier_donnees()
            dossier.mkdir(parents=True, exist_ok=True)
            journal = open(dossier / "dictee.log", "a", buffering=1, encoding="utf-8")
            sys.stdout = sys.stderr = journal
            print("\n=== Démarrage de Dictée ===")
        except Exception:
            pass
    faulthandler.enable()       # si l'app plante, la cause s'écrit dans le Terminal (ou le journal)
    app = QApplication(sys.argv)
    app.setApplicationName(NOM_AFFICHE)
    app.setQuitOnLastWindowClosed(False)
    ui.mode_accessoire()
    theme.preparer(app)
    changement = {"en_cours": False}

    def sur_changement_theme(_schema=None) -> None:
        if changement["en_cours"]:
            return
        changement["en_cours"] = True
        try:
            theme.preparer(app)
        finally:
            changement["en_cours"] = False

    try:
        app.styleHints().colorSchemeChanged.connect(sur_changement_theme)
    except Exception:
        pass
    app.setWindowIcon(QIcon(ui.pixmap_icone_app(256)))

    # Modes debug : l'interface seule, avec des autorisations simulées, sans toucher à tes vrais réglages
    #   python dictee_gui.py --debug-ok       toutes les autorisations semblent accordées
    #   python dictee_gui.py --debug-manque   aucune n'est accordée (« Autoriser » les accorde)
    mode_debug = None
    if "--debug-ok" in sys.argv:
        mode_debug = "ok"
    elif "--debug-manque" in sys.argv:
        mode_debug = "manque"
    if mode_debug:
        os.environ["DICTEE_DOSSIER"] = tempfile.mkdtemp(prefix="dictee-debug-")
        perms.simuler(mode_debug)
        print(
            f"MODE DEBUG : autorisations simulées ({mode_debug}). Ni le micro, ni la touche, ni le "
            "modèle ne sont utilisés, et tes vrais réglages ne sont pas modifiés.",
            flush=True,
        )

    # une seule instance à la fois (sinon le texte serait collé deux fois)
    nom_verrou = "dictee-locale-debug.lock" if mode_debug else "dictee-locale.lock"
    verrou = QLockFile(os.path.join(tempfile.gettempdir(), nom_verrou))
    verrou.setStaleLockTime(0)
    if not verrou.tryLock(200):
        QMessageBox.information(None, NOM_AFFICHE, "Dictée est déjà lancée : regarde dans la barre de menus.")
        return 0

    cfg = config.charger()
    moteur = Moteur(cfg)
    bulle = ui.Bulle(cfg)

    # --------------------------------------------------------- fenêtres
    assistant = {"fenetre": None}
    reglages = ui.Reglages(cfg, moteur, lambda pos: bulle.montrer_message("Ici, l'indicateur", 1500, pos))

    def redemarrer() -> None:
        verrou.unlock()
        moteur.arreter()
        if getattr(sys, "frozen", False):
            appli = config.chemin_app()
            if appli is not None:
                subprocess.Popen(["/usr/bin/open", "-n", str(appli)])
        else:
            subprocess.Popen([sys.executable] + sys.argv)
        QTimer.singleShot(250, app.quit)

    def ouvrir_assistant(page: int = 0) -> None:
        fen = assistant["fenetre"]
        if fen is None:
            fen = ui.Assistant(cfg, moteur)
            fen.redemarrer.connect(redemarrer)
            fen.finished.connect(lambda _code: apres_assistant())
            assistant["fenetre"] = fen
        fen.aller(page)
        ui.afficher_fenetre(fen)

    def apres_assistant() -> None:
        assistant["fenetre"] = None
        if perms.toutes_ok():
            moteur.demarrer_ecouteur()
        tray.setIcon(ui.icone_barre(moteur.etat_courant))

    def ouvrir_reglages(onglet: int = 0) -> None:
        reglages.recharger()
        reglages.aller_onglet(onglet)
        ui.afficher_fenetre(reglages)

    # ------------------------------------------------------ barre de menus
    tray = QSystemTrayIcon(ui.icone_barre("loading"))
    menu = QMenu()
    action_statut = QAction("Chargement du modèle…")
    action_statut.setEnabled(False)
    menu.addAction(action_statut)
    menu.addSeparator()
    menu.addAction("Réglages…", lambda: ouvrir_reglages(0))
    menu.addAction("Dictionnaire…", lambda: ouvrir_reglages(1))
    menu.addAction("Autorisations…", lambda: ouvrir_reglages(2))
    menu.addAction("Assistant de démarrage…", lambda: ouvrir_assistant(0))
    menu.addSeparator()
    menu.addAction("Quitter Dictée", app.quit)
    tray.setContextMenu(menu)
    tray.setToolTip(NOM_AFFICHE + (f" — DEBUG ({mode_debug})" if mode_debug else ""))
    tray.show()

    def libelle_touche() -> str:
        return dict(config.TOUCHES).get(cfg.get("hotkey", "alt_r"), "la touche choisie")

    def sur_etat(etat: str) -> None:
        tray.setIcon(ui.icone_barre(etat))
        textes = {
            "loading": "Chargement du modèle…",
            "idle": f"Prête — maintiens : {libelle_touche()}",
            "recording": "J'écoute…",
            "transcribing": "Transcription…",
            "error": "Erreur : modèle indisponible",
        }
        action_statut.setText(textes.get(etat, ""))
        if etat == "recording":
            bulle.montrer_ecoute()
        elif etat == "transcribing":
            bulle.montrer_transcription()
        elif etat in ("idle", "error"):
            bulle.cacher()

    def sur_info(titre: str, message: str) -> None:
        tray.showMessage(titre, message, QSystemTrayIcon.MessageIcon.Warning, 6000)

    def sur_ecouteur_ko() -> None:
        fen = assistant["fenetre"]
        if fen is not None:
            fen.signaler_ecouteur_ko()
        else:
            sur_info(
                "Autorisation manquante",
                "Dictée ne peut pas surveiller la touche : vérifie les autorisations "
                "(menu de l'icône > Autorisations…).",
            )

    premiere_fois = {"oui": True}

    def sur_modele_pret() -> None:
        if premiere_fois["oui"]:
            premiere_fois["oui"] = False
            tray.showMessage(
                NOM_AFFICHE, f"Prête. Maintiens : {libelle_touche()}",
                QSystemTrayIcon.MessageIcon.Information, 4000,
            )

    moteur.etat.connect(sur_etat)
    moteur.niveau.connect(bulle.sur_niveau)
    moteur.info.connect(sur_info)
    moteur.occupe.connect(lambda msg: bulle.montrer_message(msg, 1500))
    moteur.ecouteur_ko.connect(sur_ecouteur_ko)
    moteur.modele_pret.connect(sur_modele_pret)
    reglages.redemarrer.connect(redemarrer)
    reglages.enregistre.connect(lambda: sur_etat(moteur.etat_courant))
    app.aboutToQuit.connect(moteur.arreter)

    # ---------------------------------------------------------- démarrage
    if mode_debug:
        moteur.simuler_pret()
    else:
        moteur.charger_modele()
    permissions_ok = perms.toutes_ok()
    if permissions_ok:
        moteur.demarrer_ecouteur()

    # Options : python dictee_gui.py --assistant   (rouvre l'assistant)
    #           python dictee_gui.py --reglages    (ouvre les réglages)
    if "--reglages" in sys.argv:
        QTimer.singleShot(300, lambda: ouvrir_reglages(0))
    elif "--assistant" in sys.argv or not cfg.get("first_run_done"):
        QTimer.singleShot(300, lambda: ouvrir_assistant(0))
    elif not permissions_ok:
        QTimer.singleShot(300, lambda: ouvrir_assistant(2))
    else:
        print(
            "Dictée est lancée et tourne dans la barre de menus (icône d'onde sonore, en haut à droite). "
            "Clique dessus pour ouvrir les réglages. Ctrl+C ici pour quitter.",
            flush=True,
        )

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
