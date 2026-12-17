#!/bin/bash
# Runs FreeScribe from this source checkout on Linux, using the .venv at the repo root.
#
# The Python 3.10 from uv bundles a Tk 8.6 built without Xft, so it can only use old X
# bitmap fonts: the bundled Inter font is ignored and characters such as "…" come out as
# junk. When Ubuntu's own Tk is installed (sudo apt install libtk8.6), load it instead.
REPO="$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)"
LIB=/usr/lib/x86_64-linux-gnu
if [ -f "$LIB/libtk8.6.so" ] && [ -f "$LIB/libtcl8.6.so" ] && [ -d /usr/share/tcltk/tk8.6 ]; then
    export LD_PRELOAD="$LIB/libtcl8.6.so $LIB/libtk8.6.so${LD_PRELOAD:+ $LD_PRELOAD}"
    export TCL_LIBRARY=/usr/share/tcltk/tcl8.6
    export TK_LIBRARY=/usr/share/tcltk/tk8.6
else
    echo "Note: Ubuntu's Tk is not installed (sudo apt install libtk8.6); fonts will look wrong." >&2
fi
# The app finds its files (assets, settings, models) relative to the folder it starts in.
cd "$REPO/src/FreeScribe.client" || exit 1
exec "$REPO/.venv/bin/python" client.py "$@"
