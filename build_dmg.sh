#!/bin/bash
# Construit Dictee.app puis Dictee.dmg. À lancer SUR TON MAC :
#   bash build_dmg.sh
set -e
cd "$(dirname "$0")"

echo "==> Environnement de build"
python3 -m venv venv-build
source venv-build/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt pyinstaller

echo "==> Icône"
rm -rf Dictee.iconset Dictee.icns
mkdir Dictee.iconset
for t in 16 32 128 256 512; do
  sips -z $t $t icone.png --out "Dictee.iconset/icon_${t}x${t}.png" >/dev/null
  d=$((t * 2))
  sips -z $d $d icone.png --out "Dictee.iconset/icon_${t}x${t}@2x.png" >/dev/null
done
iconutil -c icns Dictee.iconset -o Dictee.icns
rm -rf Dictee.iconset

echo "==> Création de l'app (quelques minutes)"
rm -rf build dist
python -m PyInstaller --noconfirm --windowed --name "Dictee" \
  --icon Dictee.icns \
  --osx-bundle-identifier com.dictee.locale \
  --collect-all faster_whisper \
  --collect-all ctranslate2 \
  --collect-all onnxruntime \
  --collect-all av \
  --collect-all tokenizers \
  --hidden-import objc \
  --hidden-import AppKit \
  --hidden-import ApplicationServices \
  --hidden-import Quartz \
  --collect-all sounddevice \
  --collect-all _sounddevice_data \
  --exclude-module tkinter \
  dictee_gui.py

PLIST="dist/Dictee.app/Contents/Info.plist"
# Texte affiché par macOS quand l'app demande le micro
/usr/libexec/PlistBuddy -c "Add :NSMicrophoneUsageDescription string 'Dictee a besoin du micro pour transcrire ta voix.'" "$PLIST" || true
# App de barre de menus uniquement (pas d'icône dans le Dock)
/usr/libexec/PlistBuddy -c "Add :LSUIElement bool true" "$PLIST" || true

# Signature locale (donne une identité à l'app pour les autorisations)
codesign --force --deep --sign - dist/Dictee.app

echo "==> Création du .dmg"
rm -rf dmg_tmp Dictee.dmg
mkdir dmg_tmp
cp -R dist/Dictee.app dmg_tmp/
ln -s /Applications dmg_tmp/Applications
hdiutil create -volname "Dictee" -srcfolder dmg_tmp -ov -format UDZO Dictee.dmg
rm -rf dmg_tmp

echo ""
echo "Terminé : $(pwd)/Dictee.dmg"
