"""Vérification et demande des autorisations macOS.

macOS interdit à une app de s'accorder ces autorisations elle-même :
on peut seulement déclencher la demande ou ouvrir la bonne page des Réglages.

Chaque statut vaut True (autorisé), False (à autoriser) ou None (impossible à savoir).
"""
from __future__ import annotations

import ctypes
import subprocess
import sys
import threading
import time

IS_MAC = sys.platform == "darwin"

_BASE = "x-apple.systempreferences:com.apple.preference.security?"
URL_REGLAGES = {
    "micro": _BASE + "Privacy_Microphone",
    "accessibilite": _BASE + "Privacy_Accessibility",
    "entree": _BASE + "Privacy_ListenEvent",
}


# ----------------------------------------------------------------- mode debug
# python dictee_gui.py --debug-ok      : toutes les autorisations sont simulées « accordées »
# python dictee_gui.py --debug-manque  : toutes sont simulées « manquantes » ; le bouton
#                                        « Autoriser » les accorde (une seconde plus tard)
_SIM = {"mode": None, "etats": {}}


def simuler(mode: str) -> None:
    if mode not in ("ok", "manque"):
        raise ValueError("mode attendu : 'ok' ou 'manque'")
    _SIM["mode"] = mode
    _SIM["etats"] = {cle: mode == "ok" for cle in URL_REGLAGES}


def simulation_active() -> bool:
    return _SIM["mode"] is not None


def mode_simulation():
    return _SIM["mode"]


def _accorder_simule(cle: str) -> None:
    minuteur = threading.Timer(1.0, lambda: _SIM["etats"].__setitem__(cle, True))
    minuteur.daemon = True
    minuteur.start()


def _bibliotheque(chemin: str):
    try:
        return ctypes.cdll.LoadLibrary(chemin)
    except OSError:
        return None


def ouvrir_reglages(cle: str) -> None:
    if simulation_active():
        print(f"[debug] ouvrirait la page des Réglages : {cle}", flush=True)
        return
    if IS_MAC:
        subprocess.Popen(["open", URL_REGLAGES[cle]])


def nom_app_a_autoriser() -> str:
    if getattr(sys, "frozen", False):
        return "Dictee"
    return "Terminal (ou l'app depuis laquelle tu lances le script)"


# ------------------------------------------------------------ accessibilité
def statut_accessibilite():
    if simulation_active():
        return _SIM["etats"]["accessibilite"]
    if not IS_MAC:
        return None
    lib = _bibliotheque("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
    if lib is None:
        return None
    try:
        lib.AXIsProcessTrusted.restype = ctypes.c_bool
        return bool(lib.AXIsProcessTrusted())
    except Exception:
        return None


def demander_accessibilite() -> None:
    if simulation_active():
        _accorder_simule("accessibilite")
        return
    if not IS_MAC:
        return
    try:
        from ApplicationServices import AXIsProcessTrustedWithOptions, kAXTrustedCheckOptionPrompt

        AXIsProcessTrustedWithOptions({kAXTrustedCheckOptionPrompt: True})
    except Exception:
        ouvrir_reglages("accessibilite")


# ------------------------------------------------- surveillance de l'entrée
def statut_entree():
    if simulation_active():
        return _SIM["etats"]["entree"]
    if not IS_MAC:
        return None
    lib = _bibliotheque("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    if lib is None:
        return None
    try:
        lib.CGPreflightListenEventAccess.restype = ctypes.c_bool
        return bool(lib.CGPreflightListenEventAccess())
    except Exception:
        return None


def demander_entree() -> None:
    if simulation_active():
        _accorder_simule("entree")
        return
    if not IS_MAC:
        return
    lib = _bibliotheque("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    try:
        lib.CGRequestListenEventAccess.restype = ctypes.c_bool
        lib.CGRequestListenEventAccess()
    except Exception:
        ouvrir_reglages("entree")


# ---------------------------------------------------------------- micro
def statut_micro():
    if simulation_active():
        return _SIM["etats"]["micro"]
    if not IS_MAC:
        return None
    try:
        ctypes.cdll.LoadLibrary("/System/Library/Frameworks/AVFoundation.framework/AVFoundation")
        import objc

        classe = objc.lookUpClass("AVCaptureDevice")
        statut = int(classe.authorizationStatusForMediaType_("soun"))
        return statut == 3          # 0 = pas encore demandé, 1 = restreint, 2 = refusé
    except Exception as e:
        print("statut_micro :", repr(e), file=sys.stderr)
        return None


def _etat_micro():
    """'autorise', 'non_demande', 'refuse' (refusé ou restreint) ou None si inconnu."""
    if not IS_MAC:
        return None
    try:
        ctypes.cdll.LoadLibrary("/System/Library/Frameworks/AVFoundation.framework/AVFoundation")
        import objc

        statut = int(objc.lookUpClass("AVCaptureDevice").authorizationStatusForMediaType_("soun"))
        return {3: "autorise", 0: "non_demande"}.get(statut, "refuse")
    except Exception:
        return None


def demander_micro() -> None:
    """Déclenche la demande de macOS. Si le micro a déjà été refusé, macOS ne redemande
    jamais : on ouvre alors directement la page des Réglages."""
    if simulation_active():
        _accorder_simule("micro")
        return
    if not IS_MAC:
        return
    if _etat_micro() == "refuse":
        ouvrir_reglages("micro")
        return

    def _essai():
        try:
            import sounddevice as sd

            with sd.InputStream(channels=1):
                time.sleep(0.6)
        except Exception as e:
            print("demander_micro :", repr(e), file=sys.stderr)

    threading.Thread(target=_essai, daemon=True).start()


# ---------------------------------------------------------------- global
def toutes_ok() -> bool:
    """Vrai si la dictée peut fonctionner (un statut inconnu ne bloque pas)."""
    if not IS_MAC and not simulation_active():
        return True
    return (
        statut_micro() is not False
        and statut_accessibilite() is not False
        and statut_entree() is not False
    )
