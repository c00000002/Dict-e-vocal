"""Réglages, dictionnaire et lancement au démarrage (aucune dépendance Qt)."""
from __future__ import annotations

import copy
import json
import os
import plistlib
import re
import sys
from pathlib import Path

NOM_APP = "Dictee"
ID_APP = "com.dictee.locale"

# (identifiant, texte affiché)
TOUCHES = [
    ("alt_r", "Option droite (Alt Gr sur un clavier Windows)"),
    ("ctrl_r", "Contrôle droite"),
    ("cmd_r", "Commande droite (touche Windows de droite)"),
    ("f6", "F6"),
    ("f7", "F7"),
    ("f8", "F8"),
    ("f9", "F9"),
    ("f10", "F10"),
]

LANGUES = [
    ("fr", "Français"),
    ("en", "English"),
    ("es", "Español"),
    ("de", "Deutsch"),
    ("it", "Italiano"),
    ("pt", "Português"),
    ("", "Détection automatique"),
]

MODELES = [
    ("base", "Rapide (base)"),
    ("small", "Équilibré (small)"),
    ("medium", "Précis mais lent (medium)"),
]

POSITIONS = [
    ("bottom-center", "En bas, au centre"),
    ("top-center", "En haut, au centre"),
    ("bottom-right", "En bas à droite"),
    ("bottom-left", "En bas à gauche"),
    ("top-right", "En haut à droite"),
    ("top-left", "En haut à gauche"),
]

PAR_DEFAUT = {
    "first_run_done": False,
    "mic": "",                      # nom du micro ; "" = micro par défaut du Mac
    "hotkey": "alt_r",
    "language": "fr",
    "model": "small",
    "overlay_position": "bottom-center",
    "restore_clipboard": True,
    "vocabulary": ["Claude"],       # mots à mieux reconnaître
    "replacements": [],             # [{"from": "...", "to": "..."}]
}


# ---------------------------------------------------------------- fichiers
def dossier_donnees() -> Path:
    base = os.environ.get("DICTEE_DOSSIER")
    if base:
        return Path(base)
    return Path.home() / "Library" / "Application Support" / NOM_APP


def fichier_config() -> Path:
    return dossier_donnees() / "config.json"


def charger() -> dict:
    cfg = copy.deepcopy(PAR_DEFAUT)
    try:
        data = json.loads(fichier_config().read_text(encoding="utf-8"))
    except Exception:
        return cfg
    if not isinstance(data, dict):
        return cfg
    for cle, defaut in PAR_DEFAUT.items():
        if cle in data and isinstance(data[cle], type(defaut)):
            cfg[cle] = data[cle]
    # nettoyage du dictionnaire
    cfg["vocabulary"] = [str(m).strip() for m in cfg["vocabulary"] if str(m).strip()]
    propres = []
    for r in cfg["replacements"]:
        if isinstance(r, dict) and isinstance(r.get("from"), str) and isinstance(r.get("to"), str):
            if r["from"].strip():
                propres.append({"from": r["from"].strip(), "to": r["to"]})
    cfg["replacements"] = propres
    return cfg


def sauver(cfg: dict) -> None:
    dossier = dossier_donnees()
    dossier.mkdir(parents=True, exist_ok=True)
    tmp = fichier_config().with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, fichier_config())


# -------------------------------------------------------------- dictionnaire
def appliquer_remplacements(texte: str, regles: list) -> str:
    """Remplace des mots entiers, sans tenir compte des majuscules."""
    table = {}
    for r in regles:
        src = (r.get("from") or "").strip()
        if src:
            table[src.casefold()] = r.get("to") or ""
    if not table or not texte:
        return texte
    motifs = sorted(table, key=len, reverse=True)
    rx = re.compile(
        r"(?<!\w)(?:" + "|".join(re.escape(m) for m in motifs) + r")(?!\w)",
        re.IGNORECASE,
    )
    return rx.sub(lambda m: table.get(m.group(0).casefold(), m.group(0)), texte)


def construire_prompt(vocabulaire: list) -> str | None:
    """Texte donné à Whisper pour qu'il reconnaisse mieux certains mots."""
    mots = []
    for m in vocabulaire:
        m = str(m).strip()
        if m and m not in mots:
            mots.append(m)
    if not mots:
        return None
    prompt = "Vocabulaire : " + ", ".join(mots) + "."
    return prompt[:600]


# ------------------------------------------------- lancement au démarrage
def chemin_app() -> Path | None:
    """Chemin de Dictee.app quand on tourne dans l'app installée."""
    if getattr(sys, "frozen", False):
        for parent in Path(sys.executable).resolve().parents:
            if parent.suffix == ".app":
                return parent
    return None


def plist_demarrage() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{ID_APP}.plist"


def autostart_possible() -> bool:
    return chemin_app() is not None


def autostart_actif() -> bool:
    return plist_demarrage().exists()


def autostart_regler(actif: bool) -> bool:
    chemin = plist_demarrage()
    if not actif:
        try:
            chemin.unlink()
        except FileNotFoundError:
            pass
        return True
    app = chemin_app()
    if app is None:
        return False
    chemin.parent.mkdir(parents=True, exist_ok=True)
    contenu = {
        "Label": ID_APP,
        "ProgramArguments": ["/usr/bin/open", "-a", str(app)],
        "RunAtLoad": True,
    }
    with open(chemin, "wb") as f:
        plistlib.dump(contenu, f)
    return True
