# Dictée vocale locale (Mac)

Maintiens une touche, parle, relâche : la voix est transcrite **sur ton Mac**
(rien n'est envoyé sur internet) et le texte s'écrit là où est ton curseur.

## Ce que contient cette version

- Assistant au premier lancement : choix du micro (avec barre de volume), autorisations macOS, touche, essai
- Icône dans la barre de menus (pas d'icône dans le Dock)
- Indicateur à l'écran pendant la dictée (barres animées, position au choix)
- Dictionnaire : mots à mieux reconnaître + remplacements automatiques
- Lancement au démarrage du Mac (dans l'app installée depuis le .dmg)

## Tester avant de faire le .dmg

Dans le dossier, dans le Terminal :

```bash
source venv/bin/activate
python -m pip install -r requirements.txt
python dictee_gui.py
```

Dans ce mode, les autorisations se donnent au **Terminal**.

Dictée vit dans la **barre de menus** (icône d'onde sonore, en haut à droite). Une fois
l'assistant terminé, elle ne rouvre plus de fenêtre toute seule : clique sur l'icône pour
les réglages, ou relance avec :

```bash
python dictee_gui.py --assistant   # rouvre l'assistant de démarrage
python dictee_gui.py --reglages    # ouvre directement les réglages
```

## Modes debug (pour voir l'interface sans vraies autorisations)

```bash
python dictee_gui.py --debug-ok       # toutes les autorisations simulées « accordées »
python dictee_gui.py --debug-manque   # toutes simulées « manquantes »
```

Dans `--debug-manque`, le bouton « Autoriser » accorde l'autorisation (simulée) une seconde plus
tard : on peut ainsi parcourir tout l'assistant. Ces modes n'utilisent ni le micro, ni la touche,
ni le modèle, et utilisent un dossier de réglages temporaire : tes vrais réglages ne bougent pas.
Le titre des fenêtres affiche « DEBUG ».

## Fabriquer le .dmg

```bash
bash build_dmg.sh
```

Ouvre ensuite `Dictee.dmg`, glisse Dictee dans Applications, lance-la (clic droit > Ouvrir
la première fois). Dans l'app installée, les autorisations se donnent à **Dictee** :
l'assistant te guide.

À chaque nouvelle construction du .dmg, macOS peut redemander les autorisations.
Si une ancienne ligne « Dictee » bloque dans Réglages Système, supprime-la avec le « − » et relance.

## Fichiers

| Fichier | Rôle |
|---|---|
| `dictee_gui.py` | point d'entrée (barre de menus, fenêtres) |
| `dictee_moteur.py` | micro, Whisper, collage |
| `dictee_clavier.py` | écoute de la touche et Cmd+V (directement avec Quartz, sans pynput) |
| `dictee_ui.py` | logo, bulle, assistant, réglages |
| `dictee_theme.py` | couleurs (accent rose), thème clair et sombre |
| `dictee_config.py` | réglages, dictionnaire, lancement au démarrage |
| `dictee_permissions.py` | vérification des autorisations macOS |
| `icone.png` | icône de l'app |

Les réglages sont enregistrés dans `~/Library/Application Support/Dictee/config.json`.

## Si ça ne marche pas

- **Rien ne se passe en appuyant sur la touche** : « Surveillance de l'entrée » manquante (puis « Redémarrer Dictée »).
- **Le texte ne se colle pas** : « Accessibilité » manquante.
- **Rien n'est transcrit** : « Microphone » manquant, ou mauvais micro choisi.
- **Le bouton « Autoriser » du micro ne fait rien** : si tu as déjà refusé une fois, macOS ne redemande
  plus jamais. Utilise « Réglages » pour l'activer à la main, ou remets la demande à zéro dans le Terminal,
  puis relance l'app :
  - app installée : `tccutil reset Microphone com.dictee.locale`
  - test depuis le Terminal : `tccutil reset Microphone com.apple.Terminal`
- **L'app installée ne fait pas ce qu'il faut** : regarde le journal
  `~/Library/Application Support/Dictee/dictee.log` (colle-moi ses dernières lignes).
- **Trop lent** : Réglages > Précision > « Rapide (base) ».
