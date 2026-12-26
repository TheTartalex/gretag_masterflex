#!/bin/sh
# Riempie una cartella pacchetti/ per installare senza internet:
# l'installer di Python 3.8.10 (controllato con l'impronta di
# manutenzione.py) e le wheel win32 per Python 3.8 di requirements.txt
# (pip download chiesto per quella piattaforma: va da qualunque PC, anche
# Linux o a 64 bit; le impronte delle wheel le controlla pip all'installazione).
#
#   sh strumenti/installer/pacchetti.sh <cache> <requirements.txt> <destinazione>
#
# Lo usano costruisci.sh (installer) e aggiornamento/prepara.sh (zip).
# Prendeva il posto di "manutenzione.py offline", tolto il 7/11/2026.
set -e
CACHE="$1"; REQ="$2"; DEST="$3"
[ -n "$DEST" ] || { echo "uso: pacchetti.sh <cache> <requirements.txt> <destinazione>" >&2; exit 1; }
cd "$(git rev-parse --show-toplevel)"
mkdir -p "$CACHE" "$DEST"
PY_URL=$(sed -n 's/^PYTHON_URL = "\(.*\)"/\1/p' software/manutenzione.py)
PY_SHA=$(sed -n 's/^PYTHON_SHA256 = "\(.*\)"/\1/p' software/manutenzione.py)
PY_FILE=$(basename "$PY_URL")
if ! printf '%s  %s\n' "$PY_SHA" "$CACHE/$PY_FILE" | sha256sum -c --status 2>/dev/null; then
    curl -fsSL -o "$CACHE/$PY_FILE.tmp" "$PY_URL"
    mv "$CACHE/$PY_FILE.tmp" "$CACHE/$PY_FILE"
    printf '%s  %s\n' "$PY_SHA" "$CACHE/$PY_FILE" | sha256sum -c --status || {
        rm -f "$CACHE/$PY_FILE"
        echo "l'installer di Python scaricato non ha l'impronta attesa" >&2; exit 1; }
fi
python3 -m pip download --disable-pip-version-check -q \
    -r "$REQ" -d "$CACHE" --only-binary=:all: \
    --platform win32 --python-version 3.8 --implementation cp --abi cp38
cp "$CACHE/$PY_FILE" "$DEST/"
# solo le wheel di adesso: la cache puo' avere versioni vecchie
for w in $(sed -n 's/^\([A-Za-z0-9_.-]*\)==\([^ ]*\).*/\1-\2/p' "$REQ"); do
    w=$(echo "$w" | tr 'A-Z' 'a-z')
    trovata=""
    for f in "$CACHE"/*.whl; do
        case "$(basename "$f" | tr 'A-Z' 'a-z')" in "$w"-*) cp "$f" "$DEST/"; trovata=1 ;; esac
    done
    [ -n "$trovata" ] || { echo "wheel di $w non trovata in $CACHE" >&2; exit 1; }
done
ls "$DEST"
