#!/bin/bash
# Starts FreeScribe installed from the .deb (/opt/freescribe).
# The first time, offers to download the built-in AI model (about 2.8 GB) into the user's folder.
# Without it FreeScribe works with an AI server (Settings > AI Settings). To be asked again,
# delete ~/.local/share/FreeScribe/.model-download-asked
APP=/opt/freescribe
DATA="${XDG_DATA_HOME:-$HOME/.local/share}/FreeScribe"
NAME="gemma-2-2b-it-Q8_0.gguf"
MODEL="$DATA/models/$NAME"
ASKED="$DATA/.model-download-asked"
URL="https://huggingface.co/lmstudio-community/gemma-2-2b-it-GGUF/resolve/main/$NAME?download=true"

# Without the model, start with the built-in AI off (an AI server is set up in Settings), so the
# first start doesn't stop on "model not found". Only for a new install: existing settings are kept.
built_in_ai_off() {
    [ -f "$DATA/settings.txt" ] && return
    printf '{"editable_settings": {"Built-in AI Processing": false}}\n' > "$DATA/settings.txt"
}

offer_model() {
    [ -f "$MODEL" ] || [ -f "$APP/models/$NAME" ] || [ -f "$ASKED" ] && return
    command -v zenity >/dev/null 2>&1 && command -v wget >/dev/null 2>&1 || return
    mkdir -p "$DATA/models"
    touch "$ASKED"
    zenity --question --title="FreeScribe" --width=420 --ok-label="Download" --cancel-label="Skip" \
        --text="Download FreeScribe's built-in AI model (about 2.8 GB)?\n\nIt lets FreeScribe write notes without an AI server. If you use an AI server, choose Skip." \
        || { built_in_ai_off; return; }
    # wget prints "  12%" style progress; zenity shows it. Cancelling stops the download.
    ( wget --progress=dot:giga -O "$MODEL.part" "$URL" 2>&1 | sed -u -n 's/.* \([0-9]\+\)% .*/\1/p' ) |
        zenity --progress --title="FreeScribe" --width=420 --auto-close \
            --text="Downloading the built-in AI model (about 2.8 GB)…"
    if [ "${PIPESTATUS[1]}" -eq 0 ] && [ -s "$MODEL.part" ] && [ "$(stat -c %s "$MODEL.part")" -gt 1000000000 ]; then
        mv "$MODEL.part" "$MODEL"
    else
        pkill -f "wget --progress=dot:giga -O $MODEL.part" 2>/dev/null
        rm -f "$MODEL.part"
        built_in_ai_off
        zenity --info --title="FreeScribe" --width=420 \
            --text="The model was not downloaded. FreeScribe can still use an AI server (Settings > AI Settings).\n\nTo try again later, delete $ASKED and start FreeScribe." || true
    fi
}

offer_model
exec "$APP/FreeScribe" "$@"
