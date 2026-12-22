#!/bin/bash
# Builds the FreeScribe .deb inside Ubuntu 22.04 (with podman), so it runs on Ubuntu 22.04 and newer.
# A build made on a newer Ubuntu needs that Ubuntu's system library (glibc) and won't start on older ones.
#
#   scripts/linux/build-in-container.sh [version, e.g. 1.2.1~rc7]
#
# Uses the files in this checkout as they are (committed or not). The result is in dist/.
# Downloads are cached in ~/.cache/freescribe-build, so later builds are much faster.
set -e
REPO="$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)"
VERSION="${1:-$(git -C "$REPO" describe --tags --abbrev=0 2>/dev/null | sed 's/^v//; s/-RC/~rc/; s/-/~/g')}"
VERSION="${VERSION:-0.0.0}"
LABEL="${LABEL:-$(git -C "$REPO" describe --tags --abbrev=0 2>/dev/null || echo "v$VERSION")}"   # shown in the app
CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/freescribe-build"
OUT="$(mktemp -d "$REPO/dist/.build-XXXX" 2>/dev/null || { mkdir -p "$REPO/dist"; mktemp -d "$REPO/dist/.build-XXXX"; })"
trap 'rm -rf "$OUT"' EXIT
mkdir -p "$CACHE/pip" "$CACHE/apt"
command -v podman >/dev/null || { echo "podman is needed: sudo apt install podman"; exit 1; }

echo "Building FreeScribe $VERSION in Ubuntu 22.04 (the first build takes a while)..."
podman run --rm \
    -v "$REPO:/src:ro,Z" -v "$OUT:/out:Z" -v "$CACHE/pip:/root/.cache/pip:Z" -v "$CACHE/apt:/var/cache/apt/archives:Z" \
    -e LABEL="$LABEL" -e CMAKE_ARGS="-DGGML_NATIVE=OFF" \
    docker.io/library/ubuntu:22.04 bash -euc '
        export DEBIAN_FRONTEND=noninteractive
        rm -f /etc/apt/apt.conf.d/docker-clean
        apt-get update -qq
        apt-get install -y -qq python3 python3-venv python3-dev python3-tk build-essential cmake git \
            portaudio19-dev libportaudio2 libgl1 libglib2.0-0 >/dev/null
        mkdir /work && cd /src
        tar --exclude=./.venv --exclude=./dist --exclude=./build --exclude=./.git --exclude="*/models" \
            --exclude="*/__pycache__" --exclude="*/settings.txt" --exclude="*/activity_log.txt" \
            --exclude="*/text_shortcuts.json" --exclude="*.wav" -cf - . | tar -xf - -C /work
        cd /work
        echo "$LABEL (Linux build)" > scripts/__version__
        python3 -m venv /venv && . /venv/bin/activate
        pip install -q -U pip wheel "setuptools<81"
        pip install -q torch==2.7.1 torchaudio==2.7.1 --index-url https://download.pytorch.org/whl/cpu
        pip install -q -r client_requirements.txt -c constraints/linux.txt
        pyinstaller --log-level WARN --runtime-hook=./scripts/runtime_hooks/hook-runtime.py \
            --additional-hooks-dir=./scripts/hooks \
            --hidden-import=en_core_web_md --hidden-import=en_core_sci_md \
            --hidden-import=PIL._tkinter_finder --hidden-import=PIL.ImageTk \
            --add-data "./scripts/CPU_INSTALL.txt:install_state" \
            --add-data "./scripts/__version__:." \
            --add-data "./src/FreeScribe.client/whisper-assets:faster_whisper/assets" \
            --add-data "./src/FreeScribe.client/markdown:markdown" \
            --add-data "./src/FreeScribe.client/assets:assets" \
            --name FreeScribe --noconsole --noconfirm ./src/FreeScribe.client/client.py
        cp -a dist/FreeScribe /out/
    '
"$REPO/scripts/linux/build-deb.sh" "$OUT/FreeScribe" "$VERSION" "$REPO/dist"
