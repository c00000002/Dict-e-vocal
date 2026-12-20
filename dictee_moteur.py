"""Moteur : écoute la touche, enregistre, transcrit (Whisper local) et colle le texte."""
from __future__ import annotations

import subprocess
import threading
import time

import numpy as np
from PySide6.QtCore import QObject, QTimer, Signal

import dictee_config as config
import dictee_permissions as perms
from dictee_clavier import EcouteTouche, coller_cmd_v

FREQUENCE = 16000   # Whisper attend de l'audio à 16 kHz
DUREE_MIN = 0.4     # en dessous, l'enregistrement est ignoré (secondes)


def lister_micros() -> list:
    """Noms des micros disponibles."""
    try:
        import sounddevice as sd

        noms = []
        for d in sd.query_devices():
            if d["max_input_channels"] > 0 and d["name"] not in noms:
                noms.append(d["name"])
        return noms
    except Exception:
        return []


def indice_micro(nom: str):
    """Indice sounddevice du micro portant ce nom (None = micro par défaut)."""
    if not nom:
        return None
    try:
        import sounddevice as sd

        for i, d in enumerate(sd.query_devices()):
            if d["name"] == nom and d["max_input_channels"] > 0:
                return i
    except Exception:
        pass
    return None


def reechantillonner(audio: np.ndarray, frequence: int) -> np.ndarray:
    if frequence == FREQUENCE or len(audio) == 0:
        return audio
    n = int(len(audio) * FREQUENCE / frequence)
    anciens = np.linspace(0.0, 1.0, len(audio), endpoint=False)
    nouveaux = np.linspace(0.0, 1.0, n, endpoint=False)
    return np.interp(nouveaux, anciens, audio).astype("float32")


class Moteur(QObject):
    etat = Signal(str)          # loading | idle | recording | transcribing | error
    niveau = Signal(float)      # volume de la voix pendant l'enregistrement
    texte = Signal(str)         # texte transcrit
    info = Signal(str, str)     # titre, message (notification)
    occupe = Signal(str)        # touche pressée alors que ce n'est pas possible
    modele_pret = Signal()
    ecouteur_ko = Signal()      # la touche ne peut pas être surveillée (autorisation ?)

    def __init__(self, cfg: dict):
        super().__init__()
        self.cfg = cfg
        self.modele = None
        self.nom_modele = None
        self.etat_courant = "loading"
        self.enregistre = False
        self._verrou = threading.Lock()
        self._verrou_modele = threading.Lock()
        self._flux = None
        self._morceaux = []
        self._frequence = FREQUENCE
        self._ecouteur = None

    # ---------------------------------------------------------------- état
    def _set_etat(self, etat: str) -> None:
        self.etat_courant = etat
        self.etat.emit(etat)

    # --------------------------------------------------------------- modèle
    def charger_modele(self) -> None:
        if self._verrou_modele.locked():
            return          # un chargement est en cours : il relira le réglage à la fin
        threading.Thread(target=self._charger, daemon=True).start()

    def _charger(self) -> None:
        with self._verrou_modele:
            while True:
                nom = self.cfg.get("model", "small")
                self._set_etat("loading")
                try:
                    from faster_whisper import WhisperModel

                    modele = WhisperModel(nom, device="cpu", compute_type="int8")
                except Exception as e:
                    self.info.emit(
                        "Modèle indisponible",
                        "Le modèle n'a pas pu se charger. Au premier lancement il se "
                        f"télécharge : vérifie ta connexion internet. ({e})",
                    )
                    self._set_etat("idle" if self.modele is not None else "error")
                    return
                self.modele = modele
                self.nom_modele = nom
                if self.cfg.get("model", nom) == nom:
                    break
            self._set_etat("idle")
            self.modele_pret.emit()

    # ------------------------------------------------------------- touche
    def simuler_pret(self) -> None:
        """Mode debug : pas de modèle ni de touche réels, seulement l'interface."""
        self._set_etat("idle")

    def demarrer_ecouteur(self) -> None:
        if perms.simulation_active():
            return
        if self.ecouteur_actif():
            self.set_touche(self.cfg.get("hotkey", "alt_r"))
            return
        ecoute = EcouteTouche(self._debut, self._relache)
        ecoute.definir_touche(self.cfg.get("hotkey", "alt_r"))
        if ecoute.demarrer():
            self._ecouteur = ecoute
        else:
            self._ecouteur = None
            self.ecouteur_ko.emit()

    def ecouteur_actif(self) -> bool:
        return self._ecouteur is not None and self._ecouteur.actif()

    def set_touche(self, nom: str) -> None:
        if self._ecouteur is not None:
            self._ecouteur.definir_touche(nom)

    def arreter(self) -> None:
        if self._ecouteur is not None:
            try:
                self._ecouteur.arreter()
            except Exception:
                pass
            self._ecouteur = None
        flux, self._flux = self._flux, None
        self.enregistre = False
        if flux is not None:
            try:
                flux.stop()
                flux.close()
            except Exception:
                pass

    def _relache(self) -> None:
        # la transcription tourne dans son propre thread pour ne pas bloquer l'écoute
        threading.Thread(target=self._fin, daemon=True).start()

    # ------------------------------------------------------- enregistrement
    def _callback(self, indata, frames, temps, statut) -> None:
        if not self.enregistre:
            return
        self._morceaux.append(indata.copy())
        self.niveau.emit(float(np.sqrt(np.mean(np.square(indata)))))

    def _ouvrir_flux(self):
        try:
            import sounddevice as sd
        except Exception as e:
            self.info.emit("Micro indisponible", str(e))
            return None
        dev = indice_micro(self.cfg.get("mic", ""))
        essais = [FREQUENCE]
        try:
            essais.append(int(sd.query_devices(dev, "input")["default_samplerate"]))
        except Exception:
            pass
        derniere = None
        for frequence in essais:
            try:
                flux = sd.InputStream(
                    samplerate=frequence,
                    device=dev,
                    channels=1,
                    dtype="float32",
                    blocksize=max(256, int(frequence * 0.05)),
                    callback=self._callback,
                )
                flux.start()
                self._frequence = frequence
                return flux
            except Exception as e:
                derniere = e
        self.info.emit("Micro inaccessible", f"Impossible d'ouvrir le micro. ({derniere})")
        return None

    def _debut(self) -> None:
        if self.modele is None:
            self.occupe.emit(
                "Chargement du modèle…" if self.etat_courant == "loading" else "Modèle indisponible"
            )
            return
        with self._verrou:
            if self.enregistre or self.etat_courant == "transcribing":
                return
            self._morceaux = []
            flux = self._ouvrir_flux()
            if flux is None:
                return
            self._flux = flux
            self.enregistre = True
        self._set_etat("recording")

    def _fin(self) -> None:
        with self._verrou:
            if not self.enregistre:
                return
            self.enregistre = False
            flux, self._flux = self._flux, None
        try:
            flux.stop()
            flux.close()
        except Exception:
            pass
        morceaux, self._morceaux = self._morceaux, []
        if not morceaux:
            self._set_etat("idle")
            return
        audio = np.concatenate(morceaux).flatten().astype("float32")
        audio = reechantillonner(audio, self._frequence)
        if len(audio) / FREQUENCE < DUREE_MIN:
            self._set_etat("idle")
            return
        self._set_etat("transcribing")
        try:
            texte = self._transcrire(audio)
        except Exception as e:
            self.info.emit("Erreur de transcription", str(e))
            self._set_etat("idle")
            return
        if texte:
            self.texte.emit(texte)
            self._coller(texte)
        self._set_etat("idle")

    # --------------------------------------------------------- transcription
    def _transcrire(self, audio: np.ndarray) -> str:
        langue = self.cfg.get("language") or None
        prompt = config.construire_prompt(self.cfg.get("vocabulary", []))
        segments, _ = self.modele.transcribe(
            audio,
            language=langue,
            vad_filter=True,
            initial_prompt=prompt,
            condition_on_previous_text=False,
        )
        texte = " ".join(s.text.strip() for s in segments).strip()
        return config.appliquer_remplacements(texte, self.cfg.get("replacements", []))

    def _coller(self, texte: str) -> None:
        """Copie le texte dans le presse-papiers puis simule Cmd+V."""
        restaurer = self.cfg.get("restore_clipboard", True)
        ancien = subprocess.run(["pbpaste"], capture_output=True).stdout if restaurer else b""
        subprocess.run(["pbcopy"], input=texte.encode("utf-8"))
        time.sleep(0.05)
        coller_cmd_v()
        if restaurer:
            time.sleep(0.25)
            subprocess.run(["pbcopy"], input=ancien)
