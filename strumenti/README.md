# Strumenti

Script di servizio che non appartengono né al driver né a filmscan. Una
sottocartella per strumento, ognuna con il suo `LEGGIMI.txt` per chi lo lancia
sulla macchina.

| Strumento | Cosa fa |
|---|---|
| [`installer/`](installer/) | `Masterflex-Setup-X.Y.Z.exe` (NSIS): installa su una macchina pulita o aggiorna quella che c'è, anche senza finestre (`/S /UPDATE`); `pacchetti.sh` scarica Python e le wheel |
| [`finestra/`](finestra/) | `Masterflex.exe`, la finestra al posto della console (Win32 in C, mingw i686) |
| [`aggiornamento/`](aggiornamento/) | lo zip di prima (`prepara.sh` + `INSTALLA.bat`), con lo stesso contenuto dell'installer |

L'installer lo costruisce il workflow `installer.yml` da un tag `vX.Y.Z`
(release bozza, da pubblicare a mano). A mano, dal repository e con tutto
committato (servono `nsis`, `curl` e `pip`):

```sh
sh strumenti/installer/costruisci.sh 1.0.0 dist            # con Python e librerie (~77 MB)
sh strumenti/installer/costruisci.sh 1.0.0 dist --leggero  # solo il programma, per prove
sh strumenti/finestra/costruisci.sh                        # ricompila software/Masterflex.exe
```

Python e librerie si tengono in `dist/cache-pacchetti` e si scaricano solo
la prima volta.

Dopo l'installazione la macchina controlla da sola le versioni pubblicate
(`software/aggiornamenti.py`,
[decisione 0013](../documentazione/decisioni/0013-installer-e-versioni.md)).
Con il collegamento remoto configurato (la riserva), finché non c'è una
release segue l'ultimo commit di `main`
([decisione 0010](../documentazione/decisioni/0010-collegamento-remoto.md)).

Gli strumenti originali Gretag del carrello (Compad, SensorTest,
SelfTestInterface) restano nel pacchetto proprietario `CapriFirmware`, fuori
dal repository: `MASTERFLEX.bat` li lancia dalla voce 4 → 5.

I registri delle macchine non vanno in questo repository: contengono
percorsi e nomi delle macchine. Il collegamento remoto li manda a un
repository privato a parte.
