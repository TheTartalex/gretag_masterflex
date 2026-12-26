#!/bin/sh
# Costruisce Masterflex-Setup-<versione>.exe e SHA256SUMS.txt.
#
#   sh strumenti/installer/costruisci.sh <versione> [uscita] [--leggero] [--albero]
#
#   <versione>  X.Y.Z (senza la v del tag)
#   uscita      cartella di uscita (di serie dist/)
#   --leggero   senza pacchetti/ (Python e wheel): solo per prove
#   --albero    dai file della cartella invece che dal commit: solo per prove
#
# Il carico e' quello di prepara.sh (lo zip di prima): software/ come e' nel
# commit (git archive: niente dati locali, .bat con CRLF), ektest.exe dal
# pacchetto collaudato del driver, pacchetti/ con l'installer di Python
# 3.8.10 (con l'impronta) e le wheel win32 (pip download, impronte in
# requirements.txt), cosi' lo stesso installer va anche su una macchina
# senza internet. Serve curl e pip.
#
# Serve makensis (apt-get install -y nsis). Lo usa
# .github/workflows/installer.yml quando si crea un tag vX.Y.Z.
set -e
cd "$(git rev-parse --show-toplevel)"
VERSIONE=""
OUT="dist"
LEGGERO=""
ALBERO=""
for a in "$@"; do
    case "$a" in
        --leggero) LEGGERO=1 ;;
        --albero) ALBERO=1 ;;
        *) if [ -z "$VERSIONE" ]; then VERSIONE="$a"; else OUT="$a"; fi ;;
    esac
done
VERSIONE=${VERSIONE#v}
if ! printf '%s' "$VERSIONE" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+$'; then
    echo "uso: costruisci.sh X.Y.Z [uscita] [--leggero] [--albero]" >&2
    exit 1
fi
if [ -z "$ALBERO" ] && [ -n "$(git status --porcelain -- software strumenti)" ]; then
    echo "Ci sono modifiche non committate in software/ o strumenti/: prima il commit (o --albero per una prova)." >&2
    exit 1
fi
# Ogni file di software/ deve essere nella lista CODICE di manutenzione.py,
# altrimenti l'aggiornamento lo salta in silenzio.
MANCANTI=$(git ls-files software/ | sed 's|^software/||; s|/.*||' | sort -u | python3 -c '
import sys, re
t = open("software/manutenzione.py", encoding="utf-8").read()
codice = eval(re.search(r"^CODICE = (\[.*?\])", t, re.S | re.M).group(1))
print(" ".join(n.strip() for n in sys.stdin if n.strip() not in codice))')
if [ -n "$MANCANTI" ]; then
    echo "Non sono in CODICE (manutenzione.py) e l'aggiornamento li salterebbe: $MANCANTI" >&2
    exit 1
fi
command -v makensis >/dev/null || { echo "manca makensis: apt-get install -y nsis" >&2; exit 1; }

mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)
COMMIT=$(git rev-parse HEAD)
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
CARICO="$TMP/carico"
mkdir -p "$CARICO"

if [ -n "$ALBERO" ]; then
    # i file tracciati e quelli nuovi non ignorati, come sono adesso; i .bat
    # con CRLF come li darebbe git archive
    git ls-files -co --exclude-standard software | while read -r f; do
        [ -f "$f" ] || continue
        mkdir -p "$CARICO/$(dirname "$f")"
        cp "$f" "$CARICO/$f"
    done
    COMMIT="$COMMIT+modifiche"
else
    git archive --format=tar HEAD software | tar -x -C "$CARICO"
fi
git show HEAD:driver/EKframePnP/pacchetto/ektest.exe > "$CARICO/software/ektest.exe"
test -f "$CARICO/software/Masterflex.exe" || {
    echo "manca software/Masterflex.exe: sh strumenti/finestra/costruisci.sh" >&2; exit 1; }

if [ -z "$LEGGERO" ]; then
    sh strumenti/installer/pacchetti.sh "$OUT/cache-pacchetti" "$CARICO/software/requirements.txt" "$CARICO/pacchetti"
fi

NOME="Masterflex-Setup-$VERSIONE.exe"
KB=$(du -sk "$CARICO" | cut -f1)
makensis -V2 -INPUTCHARSET UTF8 \
    -DVERSIONE="$VERSIONE" -DCOMMIT="$COMMIT" -DCARICO="$CARICO" \
    -DUSCITA="$OUT/$NOME" -DDIMENSIONE_KB="$KB" \
    strumenti/installer/masterflex.nsi
# l'elenco delle impronte, nel formato di sha256sum: lo controlla
# aggiornamenti.py prima di lanciare l'installer
(cd "$OUT" && sha256sum "$NOME" > SHA256SUMS.txt)
ls -l "$OUT/$NOME"
cat "$OUT/SHA256SUMS.txt"
