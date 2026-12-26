# 0013 — Installer, aggiornamenti dalle versioni e finestra Masterflex.exe

- Data: 2026-12-26
- Stato: Proposta (installer ed exe compilati qui; logica degli
  aggiornamenti provata con release finte e contro l'API vera di GitHub;
  manca la prova su Windows 7: prima installazione sulla riserva, poi un
  aggiornamento /UPDATE)

## Contesto

Fino a dicembre si installava con uno zip (`prepara.sh` + `INSTALLA.bat`)
e la riserva si aggiornava da sola dall'ultimo commit di `main`
(decisione 0010). Tre limiti: ogni commit su `main` arrivava alla macchina;
il programma si usava da una console di Windows; e `prepara.sh` era rotto
dal 7/11 (usava `manutenzione.py offline`, tolto su richiesta).

Alessandro ha chiesto di prendere da LanUSB, il suo altro progetto, solo
l'installer e la logica degli aggiornamenti automatici, e di sostituire
la console con una finestra vera (anche un .exe), su Windows 7.

## Decisione

- **Installer NSIS** (`Masterflex-Setup-X.Y.Z.exe`,
  `strumenti/installer/`), come quello di LanUSB: Unicode, MUI2; un
  programma già presente si riconosce e si aggiorna senza domande; con
  `/S /UPDATE` lavora senza finestre; voce in *Programmi e funzionalità* con
  il disinstallatore. Dentro ci sono Python 3.8.10 e le wheel win32, quindi
  va anche senza internet. Il codice lo sostituisce `manutenzione.py
  aggiorna`, come sempre: dati intatti, codice vecchio in backup.
  Differenze rispetto a LanUSB:
  - si installa **per l'utente** (HKCU, `Desktop\software`): un
    aggiornamento lanciato dal programma acceso non deve fermarsi su una
    richiesta di Windows che nessuno vede. L'amministratore serve solo per
    la regola del firewall, e lo si chiede una volta alla prima
    installazione;
  - non si rilancia con un'attività pianificata (in LanUSB serve perché si
    ferma il servizio che ha lanciato l'installer): qui chi lancia aspetta;
  - il disinstallatore toglie avvio automatico, firewall, collegamenti e la
    voce nel Pannello di controllo, ma **lascia la cartella**: dentro ci sono
    ordini, scansioni e impostazioni.
- **Versioni = release GitHub con tag vX.Y.Z**. Il tag lo costruisce il
  workflow `installer.yml`, che allega l'installer e `SHA256SUMS.txt` a una
  release **bozza**; la macchina non vede le bozze. Una versione arriva alle
  macchine solo quando la si pubblica, dopo averla guardata.
- **Logica degli aggiornamenti** (`software/aggiornamenti.py`, da
  `update.rs` e `updater.rs` di LanUSB, con la sola libreria standard):
  - si prende la release più recente che non sia una bozza né una prova;
  - prima di lanciare l'installer se ne controlla l'impronta SHA-256;
  - una versione che non si è installata si segna e non si riprova da
    sola;
  - modo *automatico* (di serie) o *chiedi*, scelto nel pannello Macchina.
  Il controllo si fa ogni ora; una versione nuova si **scarica subito** ma
  si **installa all'avvio** o col tasto, mai a programma acceso da sola.
  Installata col programma acceso, mescolerebbe moduli vecchi e nuovi:
  è la regola *only_when_idle* di LanUSB, resa più stretta.
- **Chi segue cosa.** La riserva, che ha il collegamento remoto
  configurato, segue le release e, finché non ne esiste nessuna, l'ultimo
  commit di `main` come prima. Una macchina **senza** collegamento remoto
  segue **solo le release**, mai il ramo: un PC installato e lasciato lì
  (la produzione, un giorno) non deve prendersi ogni commit.
- **Masterflex.exe** (`strumenti/finestra/`): una finestra Win32 in C,
  compilata con mingw-w64 i686, statica, che importa solo DLL di sistema di
  Windows 7. Ha i tasti delle voci del menu e lo stato del programma:
  interfaccia, agente, Python, versione, aggiornamento. "Avvia" lancia
  `MASTERFLEX.bat` senza console e la finestra dell'agente parte ridotta a
  icona; le voci che fanno domande aprono la loro console; "Ferma" chiude
  interfaccia e agente con `riavvia.py --ferma`, che a lavoro in corso non
  ferma niente se non lo si conferma. L'exe non contiene logica:
  `MASTERFLEX.bat` resta l'unico punto in cui si decide cosa parte
  (decisione 0005), e serve ancora per l'avvio automatico e come ripiego.
  L'exe compilato si committa in `software/`: la compilazione è riproducibile
  e il workflow avvisa se non corrisponde al sorgente.

## Conseguenze

- Dopo la prima release pubblicata, su `main` si lavora senza che arrivi
  alla riserva: alla riserva arriva ciò che si pubblica come versione. Fino
  ad allora vale ancora "quello che va su `main` arriva alla riserva".
- Pubblicare una versione (il repository è pubblico) è un passo che chiede
  l'ok di Alessandro.
- Se un aggiornamento cambia `requirements.txt` e lo si installa col tasto
  a programma acceso, pip non può sostituire le librerie in uso: lo dice, e
  si ripara con *Installa / ripara*. All'avvio non succede.
- `prepara.sh` e lo zip restano, riparati: Python e le wheel li scarica
  `strumenti/installer/pacchetti.sh` per tutti e due.
- Su Windows 7 né l'installer né l'exe sono ancora stati lanciati: Wine non
  parte nel container in cui si sono costruiti. La prima prova è sulla
  riserva.
