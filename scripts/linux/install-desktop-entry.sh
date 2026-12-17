#!/bin/bash
# Adds FreeScribe (run from this source folder) to the desktop's app menu, so it can be
# started and pinned to the dock like any other app. Run it again after moving the folder.
# Remove with:  rm ~/.local/share/applications/freescribe-source.desktop
set -e
REPO="$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)"
LAUNCHER="$REPO/scripts/linux/run-from-source.sh"
ICON="$REPO/src/FreeScribe.client/assets/logo.png"
DIR="$HOME/.local/share/applications"
ENTRY="$DIR/freescribe-source.desktop"

[ -x "$LAUNCHER" ] || { echo "Not found or not executable: $LAUNCHER"; exit 1; }
mkdir -p "$DIR"
cat > "$ENTRY" <<EOF
[Desktop Entry]
Type=Application
Name=FreeScribe
GenericName=AI Medical Scribe
Comment=Record visits, write notes and dictate (run from source)
Exec="$LAUNCHER"
Path=$REPO/src/FreeScribe.client
Icon=$ICON
Terminal=false
Categories=Office;MedicalSoftware;
Keywords=scribe;dictation;notes;medical;
StartupNotify=true
StartupWMClass=Tk
EOF
chmod 644 "$ENTRY"
update-desktop-database "$DIR" 2>/dev/null || true
echo "Added FreeScribe to the app menu: $ENTRY"
