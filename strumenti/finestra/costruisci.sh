#!/bin/sh
# Compila Masterflex.exe (Win32, 32 bit, senza dipendenze) in software/.
#
#   sh strumenti/finestra/costruisci.sh
#
# Serve mingw-w64 per i686: apt-get install -y gcc-mingw-w64-i686
# L'exe compilato si committa in software/ (gli aggiornamenti dal ramo e
# l'installer lo prendono da li'); va ricompilato e committato a ogni
# modifica di masterflex.c.
set -e
QUI=$(cd "$(dirname "$0")" && pwd)
cd "$QUI"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
i686-w64-mingw32-windres masterflex.rc -O coff -o "$TMP/risorse.o"
# -static: niente DLL di mingw da portarsi dietro; -D__USE_MINGW_ANSI_STDIO=0:
# le printf di msvcrt, che Windows 7 ha di serie
i686-w64-mingw32-gcc -std=c99 -O2 -s -Wall -Wextra -Wno-unused-parameter -Wno-missing-field-initializers \
    -municode -mwindows -static -D__USE_MINGW_ANSI_STDIO=0 \
    -o ../../software/Masterflex.exe masterflex.c "$TMP/risorse.o" \
    -Wl,--no-insert-timestamp -lws2_32 -lcomctl32 -lshell32
ls -l ../../software/Masterflex.exe
