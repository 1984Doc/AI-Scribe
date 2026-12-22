#!/bin/bash
# Build it on the oldest Ubuntu it should run on: scripts/linux/build-in-container.sh does (22.04).
# Packages a PyInstaller build of FreeScribe (the dist/FreeScribe folder) as a .deb for Ubuntu
# and Debian. The app goes in /opt/freescribe, with a launcher in /usr/bin and an app-menu entry.
#
#   scripts/linux/build-deb.sh <path to dist/FreeScribe> <version, e.g. 1.2.1~rc7> [output folder]
#
# The built-in AI model is not included (2.8 GB): the launcher offers to download it on first start.
# Tk comes from the system (libtk8.6): the Tk that Python builds bundle has no Xft, so the app's
# fonts and characters such as "…" would come out wrong.
set -e
DIST="$(readlink -f "${1:?the PyInstaller dist/FreeScribe folder}")"
VERSION="${2:?a version such as 1.2.1~rc7}"
OUT="$(readlink -f "${3:-.}")"
HERE="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
ICON="$HERE/../../src/FreeScribe.client/assets/logo.png"
[ -x "$DIST/FreeScribe" ] || { echo "No FreeScribe program in $DIST"; exit 1; }

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
APP="$STAGE/opt/freescribe"
mkdir -p "$APP" "$STAGE/usr/bin" "$STAGE/usr/share/applications" "$STAGE/usr/share/icons/hicolor/256x256/apps" "$STAGE/DEBIAN"
cp -a "$DIST/." "$APP/"

# Use the system's Tcl/Tk, sound and C++ libraries: remove the bundled copies (the loader then finds
# the system's). The bundled ones come from the Ubuntu the build was made on: its sound libraries can't
# reach a newer sound server (PipeWire: the microphone fails with "Invalid sample rate"), and the
# system's libraries need a C++ library at least as new as their own.
INTERNAL="$APP/_internal"
rm -f "$INTERNAL"/libtcl8.6.so* "$INTERNAL"/libtk8.6.so* "$INTERNAL"/libportaudio.so* "$INTERNAL"/libasound.so* \
    "$INTERNAL"/libjack.so* "$INTERNAL"/libstdc++.so* "$INTERNAL"/libgcc_s.so*
for pair in "_tcl_data:/usr/share/tcltk/tcl8.6" "_tk_data:/usr/share/tcltk/tk8.6"; do
    name="${pair%%:*}"; target="${pair#*:}"
    if [ -e "$INTERNAL/$name" ]; then
        rm -rf "${INTERNAL:?}/$name"
        ln -s "$target" "$INTERNAL/$name"
    fi
done

install -m 755 "$HERE/freescribe-launcher.sh" "$STAGE/usr/bin/freescribe"
install -m 644 "$ICON" "$STAGE/usr/share/icons/hicolor/256x256/apps/freescribe.png"
cat > "$STAGE/usr/share/applications/freescribe.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=FreeScribe
GenericName=AI Medical Scribe
Comment=Record visits, write notes and dictate
Exec=/usr/bin/freescribe
Icon=freescribe
Terminal=false
Categories=Office;MedicalSoftware;
Keywords=scribe;dictation;notes;medical;
StartupNotify=true
StartupWMClass=Tk
EOF

SIZE="$(du -sk "$STAGE/opt" | cut -f1)"
cat > "$STAGE/DEBIAN/control" <<EOF
Package: freescribe
Version: $VERSION
Section: misc
Priority: optional
Architecture: amd64
Installed-Size: $SIZE
Depends: libtk8.6, libtcl8.6, libportaudio2, libasound2 | libasound2t64, libstdc++6, ffmpeg
Recommends: zenity, wget
Maintainer: FreeScribe <noreply@users.noreply.github.com>
Homepage: https://github.com/ClinicianFOCUS/FreeScribe
Description: AI medical scribe
 Records a visit, transcribes it and writes the note, with live dictation,
 text shortcuts and a Chrome extension for the EMR. Works with an AI server
 or the built-in AI model, which it offers to download on first start.
EOF
cat > "$STAGE/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -t /usr/share/icons/hicolor || true
EOF
chmod 755 "$STAGE/DEBIAN/postinst"

chmod -R u+rwX,go+rX,go-w "$STAGE"
mkdir -p "$OUT"
DEB="$OUT/FreeScribe_${VERSION}_amd64.deb"
fakeroot dpkg-deb --build -Zxz "$STAGE" "$DEB"
echo "Built $DEB"
