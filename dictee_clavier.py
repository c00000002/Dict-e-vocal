"""Écoute d'une touche maintenue et collage (Cmd+V), directement avec Quartz.

On n'utilise plus pynput : sur les macOS récents il appelle l'API de disposition du
clavier hors du thread principal, ce qui fait planter l'app (« Illegal instruction »).
Ici, aucun appel de ce genre : on lit seulement les codes de touche.
"""
from __future__ import annotations

import queue
import sys
import threading
import time

# nom -> (code de touche macOS, masque du drapeau « touche enfoncée » pour les modificateurs)
TOUCHES = {
    "alt_r": (61, 0x00000040),      # Option droite (Alt Gr)
    "ctrl_r": (62, 0x00002000),     # Contrôle droite
    "cmd_r": (54, 0x00000010),      # Commande droite
    "f6": (97, None),
    "f7": (98, None),
    "f8": (100, None),
    "f9": (101, None),
    "f10": (109, None),
}

CODE_V = 9                          # touche V
EVT_KEY_DOWN, EVT_KEY_UP, EVT_FLAGS = 10, 11, 12
EVT_TAP_TIMEOUT, EVT_TAP_USER = 0xFFFFFFFE, 0xFFFFFFFF   # macOS a coupé l'écoute


class EcouteTouche:
    """Appelle sur_appui() quand la touche est enfoncée et sur_relache() quand elle est relâchée."""

    def __init__(self, sur_appui, sur_relache):
        self._sur_appui = sur_appui
        self._sur_relache = sur_relache
        self._code, self._masque = TOUCHES["alt_r"]
        self._enfonce = False
        self._ok = False
        self._q = None              # module Quartz
        self._tap = None
        self._boucle = None
        self._file = None
        self._pret = threading.Event()
        self._thread = None

    # ------------------------------------------------------------- réglage
    def definir_touche(self, nom: str) -> None:
        self._code, self._masque = TOUCHES.get(nom, TOUCHES["alt_r"])
        self._enfonce = False

    def actif(self) -> bool:
        return self._ok and self._thread is not None and self._thread.is_alive()

    # ----------------------------------------------------------- démarrage
    def demarrer(self, attente: float = 2.0) -> bool:
        if self.actif():
            return True
        self._file = queue.Queue()
        self._pret = threading.Event()
        self._ok = False
        self._enfonce = False
        threading.Thread(target=self._distribuer, args=(self._file,), daemon=True).start()
        self._thread = threading.Thread(target=self._executer, daemon=True)
        self._thread.start()
        self._pret.wait(attente)
        if not self._ok:
            self.arreter()
        return self._ok

    def arreter(self) -> None:
        self._ok = False
        q, boucle = self._q, self._boucle
        self._boucle = None
        self._tap = None
        if q is not None and boucle is not None:
            try:
                q.CFRunLoopStop(boucle)
            except Exception:
                pass
        if self._file is not None:
            self._file.put(None)    # arrête le thread qui distribue les événements
        self._enfonce = False

    # ------------------------------------------------------------- interne
    def _executer(self) -> None:
        try:
            import Quartz

            self._q = Quartz
            masque = (1 << EVT_KEY_DOWN) | (1 << EVT_KEY_UP) | (1 << EVT_FLAGS)
            tap = Quartz.CGEventTapCreate(
                Quartz.kCGSessionEventTap,
                Quartz.kCGHeadInsertEventTap,
                Quartz.kCGEventTapOptionListenOnly,
                masque,
                self._callback,
                None,
            )
            if tap is None:
                print(
                    "Écoute de la touche impossible : autorisation « Surveillance de l'entrée » manquante ?",
                    file=sys.stderr,
                )
                return
            source = Quartz.CFMachPortCreateRunLoopSource(None, tap, 0)
            boucle = Quartz.CFRunLoopGetCurrent()
            Quartz.CFRunLoopAddSource(boucle, source, Quartz.kCFRunLoopCommonModes)
            Quartz.CGEventTapEnable(tap, True)
            self._tap, self._boucle = tap, boucle
            self._ok = True
            self._pret.set()
            Quartz.CFRunLoopRun()
        except Exception as e:
            print("Écoute de la touche :", repr(e), file=sys.stderr)
        finally:
            self._ok = False
            self._pret.set()

    def _callback(self, proxy, type_, event, refcon):
        try:
            Quartz = self._q
            if type_ in (EVT_TAP_TIMEOUT, EVT_TAP_USER):
                # macOS a coupé l'écoute : on la rétablit et on évite un enregistrement bloqué
                Quartz.CGEventTapEnable(self._tap, True)
                self._changer(False)
                return event
            if Quartz.CGEventGetIntegerValueField(event, Quartz.kCGKeyboardEventKeycode) != self._code:
                return event
            if self._masque is not None:
                if type_ == EVT_FLAGS:
                    self._changer(bool(Quartz.CGEventGetFlags(event) & self._masque))
            elif type_ == EVT_KEY_DOWN:
                if not Quartz.CGEventGetIntegerValueField(event, Quartz.kCGKeyboardEventAutorepeat):
                    self._changer(True)
            elif type_ == EVT_KEY_UP:
                self._changer(False)
        except Exception as e:
            print("Écoute de la touche (événement) :", repr(e), file=sys.stderr)
        return event

    def _changer(self, enfonce: bool) -> None:
        if enfonce == self._enfonce:
            return
        self._enfonce = enfonce
        if self._file is not None:
            self._file.put(enfonce)

    def _distribuer(self, file) -> None:
        """Traite les événements un par un, dans l'ordre, hors de l'écoute système."""
        while True:
            evenement = file.get()
            if evenement is None:
                return
            try:
                (self._sur_appui if evenement else self._sur_relache)()
            except Exception as e:
                print("Écoute de la touche (action) :", repr(e), file=sys.stderr)


def coller_cmd_v() -> None:
    """Simule Cmd+V (il faut l'autorisation « Accessibilité »)."""
    import Quartz

    source = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStateHIDSystemState)
    for enfonce in (True, False):
        evenement = Quartz.CGEventCreateKeyboardEvent(source, CODE_V, enfonce)
        Quartz.CGEventSetFlags(evenement, Quartz.kCGEventFlagMaskCommand)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, evenement)
        time.sleep(0.01)
