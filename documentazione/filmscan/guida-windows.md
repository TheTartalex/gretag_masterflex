# Masterflex D1008 — la macchina che fa tutto

> Guida per chi usa la macchina tutti i giorni. Tutto passa dalla finestra
> **Masterflex** (`Masterflex.exe`, collegamento sul desktop) o dal menu
> classico **`MASTERFLEX.bat`**, nella cartella [`software/`](../../software/).
> Aggiornata il 26/12/2026.

Una macchina sola: il PC con Windows 7 a 32 bit. Dentro c'è la scheda
originale dello scanner, e sopra gira tutto: l'agente che parla alla macchina
e l'interfaccia web che si comanda dal tablet.

Windows 7 x86 non è un ripiego. Windows a 64 bit accetta solo driver firmati,
e né il driver Kodak del 2001 né il nostro EKframePnP lo sono. La versione a
32 bit non lo pretende.

## Cosa serve

1. **Python 3.8.10 a 32 bit.** Non serve installarlo a mano: la voce
   *Installa / ripara* di `MASTERFLEX.bat` lo scarica da python.org, ne
   controlla l'impronta e lo installa. Se la macchina non riesce a scaricare
   (su Windows 7 capita, per il TLS), si prepara il pacchetto su un altro PC
   (vedi *Senza internet*). I 32 bit sono obbligatori: l'SDK dello scanner è
   a 32 bit e un processo a 64 bit non può caricarlo.
2. Il software originale copiato in `C:\MasterflexD\`. Serve almeno la
   cartella `Scanner` (SDK, IniFiles, Firmware). Per i controlli del carrello,
   anche `C:\MasterflexD\CapriFirmware`.
3. Il driver della scheda installato e in esecuzione (servizio `EKFrame`):
   - sulla **macchina di produzione** resta l'originale, che si installa con
     `INSTALL.BAT` del software originale, cartella
     `InstallService\KodakFirmware\Driver`, da amministratore;
   - sulla **macchina di riserva** l'originale non funziona e si usa
     [EKframePnP](../../driver/EKframePnP/).

## La finestra Masterflex

Doppio clic su **Masterflex** sul desktop. In alto lo stato: interfaccia
accesa o spenta, agente dello scanner, Python, versione installata e se ce
n'è una nuova. Sotto, i tasti:

- **Scansione**: *Avvia la scansione* (macchina vera), *Avvia senza motori*,
  *Apri l'interfaccia* (se il browser è stato chiuso), *Ferma interfaccia e
  agente* (a rullo in corso non ferma niente, se non lo si conferma).
- **Macchina**: collaudi dello scanner, firmware del carrello, osservatore,
  stampa e densitometro del programma originale.
- **Programma**: *Aggiorna*, collegamento remoto, avvio automatico,
  *Installa / ripara*, cartella dei registri, menu classico.

Con *Avvia* non si apre nessuna console: la finestra dell'agente parte
ridotta a icona nella barra (i suoi messaggi sono lì, a un clic) e
l'interfaccia si apre da sola. Le voci che fanno domande (collaudi,
firmware...) aprono la loro finestra nera, come prima. Chiudere Masterflex
non ferma la scansione.

## Il menu classico

Le stesse voci sono in **`MASTERFLEX.bat`**, che resta per l'avvio
automatico e come ripiego (doppio clic; la prima volta tasto destro,
*Esegui come amministratore*, per il firewall):

```
 AVVIO      Invio  l'ultimo modo usato
                1  completo, macchina vera (chiude il programma originale)
                2  completo, motori fermi, solo letture (per prove)
                3  man in the middle: programma originale + osservatore
 COLLAUDI       4  collaudo dello scanner:
                     1 senza pellicola  2 con pellicola  3 infrarosso
                     4 codice DX        5 strumenti originali del carrello
                5  firmware del carrello (richiesta 1.15)
                6  collegamento remoto: registri e aggiornamenti
 MANUTENZIONE   7  installa / ripara
                8  avvio automatico all'accensione
                9  programma originale: stampa e densitometro
               10  disinstalla
```

## Installazione

Un solo file: **`Masterflex-Setup-X.Y.Z.exe`**, dalle release del
repository. Doppio clic. Va bene sia su una macchina pulita sia per
aggiornare:

- se il programma non c'è, propone `Desktop\software`, lo copia e installa
  Python 3.8.10 e le librerie che ha dentro, senza internet; Windows chiede
  conferma una volta, per aprire la porta 8080 sul firewall (il tablet);
- se c'è, lo aggiorna senza domande e lascia ordini, scansioni,
  calibrazioni, impostazioni e modo di lavoro; il codice di prima va in
  `backup\codice-<data>`.

Mette il collegamento **Masterflex** sul desktop e nel menu Start, e la voce
in *Programmi e funzionalità*. Disinstallando si tolgono avvio automatico,
firewall e collegamenti, ma la cartella con ordini e scansioni resta.
L'avvio automatico si attiva dopo, dalla voce *Avvio automatico*. (Lo zip di
prima, con `INSTALLA.bat`, si può ancora preparare con
`strumenti/aggiornamento/prepara.sh`.)

**Gli aggiornamenti** arrivano da soli. Ogni ora il programma guarda se c'è
una versione nuova pubblicata; se c'è la scarica, ne controlla l'impronta e
la installa al primo avvio (o subito, col tasto *Installa l'aggiornamento*
nel pannello Macchina, e poi *Riavvia*). Nel pannello si può scegliere che
la installi solo col tasto. Una versione che non si installa non si riprova
da sola. Con il collegamento remoto configurato (voce **6**) la macchina
manda anche i suoi registri, senza i dati dei clienti, a un repository
privato, e finché versioni pubblicate non ce ne sono prende l'ultimo codice
del ramo `main`.

La voce **7** si può rifare quando si vuole: installa Python se manca, le
librerie alle versioni giuste (numpy 1.22.4: la 1.24.4 fa cadere Python su
questa CPU), crea le cartelle, apre la porta 8080 sul firewall, controlla
driver, scheda, SDK e firmware del carrello, e dice cosa manca.

## Tutti i giorni

Si lavora in uno di due modi, e il programma ricorda l'ultimo usato:
**Invio** nel menu riparte con quello, ed è quello dell'avvio automatico.

- **Completo** (voce **1**; la **2** tiene fermi i motori, per le prove). Chiude tutti i programmi che partono da `C:\MasterflexD`
  (il programma originale si apre da solo e terrebbe scheda e carrello),
  poi fa partire:
  1. l'agente, che parla allo scanner con l'SDK originale;
  2. l'interfaccia web, pubblicata sulla rete locale, che **si connette da
     sola** appena l'agente ha lo scanner pronto (circa 40 secondi).

  La chiusura avviene solo prima di avviare l'agente: dopo, alcuni
  programmi di quella cartella (il GateControl del carrello) li usa l'SDK
  dell'agente. TeamViewer, AnyDesk, Chrome e Windows non stanno lì e non si
  toccano.
- **Man in the middle** (voce **3**): il programma originale resta, e
  l'agente non parte. Vedi più sotto.

**La calibrazione di ogni giorno.** Finché oggi non è stata fatta, anteprima
e scansione si rifiutano e il tasto **Calibra** è evidenziato. Calibra
prima porta a zero i motori del carrello (tamburo, guide, lente, CCD), che
senza il programma originale nessuno azzera più, poi legge la luce a
percorso vuoto. Con i motori bloccati l'azzeramento si salta, e il diario lo
dice.

I due processi sono separati di proposito: se l'SDK del 2001 si blocca,
l'interfaccia resta viva, lo segnala, e si riparte senza perdere l'ordine.

All'avvio compare l'indirizzo da aprire sul tablet, per esempio:

```
http://192.168.1.42:8080/?t=90780016
```

Le otto cifre dopo `?t=` sono il PIN. Chi apre l'indirizzo senza PIN se lo
vede chiedere, come al bancomat. Cambia a ogni accensione. Dopo cinque
tentativi sbagliati il server si chiude per mezzo minuto: otto cifre si
indovinerebbero, se nessuno contasse i tentativi.

All'avvio la pagina si apre da sola sul monitor della macchina. Sul desktop
resta una scorciatoia aggiornata all'indirizzo del momento: se si chiude la
finestra, si riapre da lì.

## Chiaro o scuro

In alto a destra, accanto allo STOP, c'è un'iconcina: sole o luna. Cambia il
tema della pagina: chiaro per il banco illuminato e per il tablet, scuro per
il monitor della macchina in penombra.

La scelta vale per quello schermo. Il tablet può stare sul chiaro e il
monitor della macchina sullo scuro nello stesso momento: è una preferenza
dello schermo, non dell'operatore.

Il contorno attorno alla fotografia resta grigio in tutti e due i temi, di
proposito. Un bianco pieno intorno a un'immagine la fa sembrare più scura e
più contrastata di quello che è, e quell'immagine si guarda proprio per
giudicare colore e densità.

## La prima volta, in quest'ordine

1. Voce **5** (firmware del carrello) e voce **4 → 5** (selftest di
   servizio del carrello), con il percorso pellicola **vuoto**.
2. Voce **2** (motori fermi) e voce **4 → 1** (collaudo senza pellicola):
   luce, colori e sensore arrivano giusti?
3. Voce **1**, poi voce **4 → 2** con una **pellicola di prova**, mai quella
   di un cliente.
4. Prima di tutto questo, se non c'è ancora: il backup del Parameter Flash
   dal programma di servizio del carrello. Dentro ci sono le tarature fatte
   una volta sola da un tecnico, con pellicole di prova che oggi non si
   comprano più.

> **28 ottobre 2026:** il problema delle guide (all'avvio andavano a fine
> corsa continuando a spingere) è risolto per il 135. Con APS e 110 la prima
> volta mano sull'interruttore. Vedi
> [stato.md](../stato.md#problemi-aperti-in-ordine-di-priorità) e
> [carrello-capri.md](../hardware/carrello-capri.md).

## Impostazioni della macchina, Digital ICE, posizionamento a mano

Nella scheda **Macchina**, *Impostazioni macchina* (si ricordano):

- **Esposizione automatica** (accesa): Calibra fa anche la calibrazione
  della macchina stessa, come il programma originale, e le letture usano i
  suoi tempi di esposizione; a inizio rullo si misura il fattore per
  canale. Spenta: tempi di fabbrica, uguali per tutti i canali. Dopo averla
  cambiata va rifatta la calibrazione: il programma lo chiede.
- **Pressore automatico** (acceso): il pressore scende per ogni lettura,
  così la pellicola resta piatta, e risale prima di ogni movimento. Se non
  risale, il rullo si ferma.
- **Avanzamento automatico** (acceso): il carrello cerca da solo il
  fotogramma. Spento: per ogni fotogramma si apre il video.
- **Stato della testa**: temperature e tensioni di alimentazione, a
  richiesta.
- **Alza pressore**: libera la pellicola senza muoverla. Funziona anche con
  lo STOP EMERGENZA attivo.
- **Autofocus**: quello del carrello (`gi_focus`) con la ricerca completa,
  di serie, oppure con la ricerca breve, oppure la lente alla posizione
  nominale, oppure spento. Si fa sul primo fotogramma di ogni striscia, col
  pressore giù, e col tasto **Fuoco**. Se il fuoco non si trova, la lente
  torna alla posizione nominale e il rullo continua.

**Finestre del carrello (tecnico)**, sempre in Macchina: aprono sul monitor
della macchina, non sul tablet, le finestre del programma Gretag del
carrello (servizio, autofocus, pulizia del lettore DX). Da lì i motori si
muovono senza i nostri limiti: solo per il tecnico.

**Il tasto Fotogramma ›** in basso fa muovere la pellicola: il carrello
porta in finestra lo scatto successivo, come farebbe durante il rullo. Non
scansiona e non aggiorna l'immagine sullo schermo, che resta l'ultima
anteprima: per vederlo si preme **Anteprima**, oppure si accende la
**Diretta**.

**Diretta**, sopra l'immagine: il video della macchina, circa due immagini
al secondo, finché resta acceso. Con *Negativo* si vede la pellicola com'è,
con *Positivo* invertita. Intanto *Fotogramma ›* e i movimenti a mano si
possono usare. Si spegne da sola quando parte un lavoro (anteprima,
calibrazione, rullo): la macchina serve a lui.

**Digital ICE** si sceglie quando si crea il rullo. Acceso, si legge anche
l'infrarosso e si puliscono polvere e graffi; è più lento. Il motore si
sceglie in *Impostazioni macchina*: **filmscan** (il nostro, di serie),
**openICE**, **aperto**, la libreria **Kodak** della macchina o la pulizia
**semplice** ([decisione 0012](../decisioni/0012-digital-ice-aperto.md)).
I motori aperti girano anche sugli elaboratori della rete; quello Kodak solo
sulla macchina.

**Posizionamento a mano.** Se il carrello non trova il fotogramma (negativo
sbiadito, interfotogramma che non si vede) o se l'avanzamento automatico è
spento, si apre da solo il video: un'immagine in bianco e nero, circa una al
secondo, presa dal video della macchina stessa (lo stesso del programma
originale). Coi tasti **‹ 1 mm**, **1 mm ›**, **« 20 mm**, **20 mm »** si porta
il fotogramma in finestra, poi **Acquisisci**. *Fotogramma ›* riprova col
carrello, *Striscia finita* espelle e aspetta la successiva, *Fine rullo*
chiude.

**Numeri dal bordo.** Se la macchina li legge, a fine rullo i fotogrammi si
riordinano secondo quei numeri, file compresi: le strisce si possono
inserire in qualunque ordine. Per ora la macchina non li passa ancora: i
fotogrammi restano nell'ordine di scansione.

## Riaprire un fotogramma, Stampa e Scarta, Applica al rullo

Toccando un fotogramma nella striscia si riapre dal suo grezzo, senza
rimettere la pellicola, e sopra l'immagine compare una barra:

- **Stampa** / **Scarta**: la scelta per il cliente (stella o miniatura
  sbiadita). Nell'archivio, *Scarica le foto da stampare* prende solo
  quelle con la stella. Si possono segnare anche a rullo in corso.
- **Salva**: riesporta quel fotogramma con le regolazioni di adesso (Colore,
  Ritocco, LUT), sopra il file di prima. Il grezzo non cambia.
- **Applica al rullo**: lo stesso su tutti i fotogrammi del rullo, uno dopo
  l'altro (i vuoti restano vuoti). Si può fermare con STOP.
- **Chiudi**: toglie la barra.

Dentro ogni file esportato (TIFF e JPEG) ci sono ordine, rullo, numero di
fotogramma e di bordo, pellicola, data di scansione, scanner e i dpi veri:
un file preso dall'archivio dice da solo da dove viene. Il nome del cliente
no.

**Negativo lineare** (Macchina, *Impostazioni macchina*): accanto a ogni
foto anche il negativo com'è uscito dal sensore, canali allineati e
calibrati, senza inversione né correzioni, in **DNG** (Lightroom e Negative
Lab Pro lo trattano come un RAW) o **TIFF 16 bit**. Circa 18 MB a
fotogramma. Nell'archivio: *Scarica i negativi lineari*.

## Colore di rullo, negativi chiari e scuri, densità locale

- **Il colore si decide sul rullo**, non sul singolo fotogramma: base della
  pellicola ed equilibrio dei grigi si misurano su tutti i fotogrammi
  normali, e il singolo scatto se ne discosta solo un poco. Un prato o un
  muro rosso non spostano più il colore. Il primo fotogramma aspetta che
  ce ne siano almeno quattro letti (la lettura intanto va avanti).
- Se la macchina legge il **codice DX**, il programma si ricorda della
  pellicola (`pellicole.json`): anche una striscia di 3-4 fotogrammi parte
  dal colore giusto. Il DX finisce nel diario e nei file.
- I negativi **sottoesposti** (chiari) ricevono più contrasto nei toni bassi
  e meno rumore di colore; quelli **sovraesposti** (densi) una spalla
  morbida sulle alte luci; i **velati** un nero più deciso. Non entrano nel
  colore del rullo. Lo dicono gli avvisi del fotogramma.
- **Luce al tungsteno**: riconosciuta e corretta all'80%, con avviso.
- **Densità locale** (Ritocco): schiarisce le grandi zone scure e scurisce
  quelle chiare senza toccare il dettaglio. Spenta di serie; si vede subito.

## La LUT, in fondo a Colore

In fondo alla scheda **Colore** si sceglie una LUT. Quella scelta si
applica da sola alla fine di ogni elaborazione, dopo tutte le altre
correzioni, a tutti gli ordini, finché non se ne sceglie un'altra o
*nessuna*. Il cursore *Intensità* la dosa (100% = piena).

- Formati: `.cube` (3D e 1D), `.lut` (Discreet/Autodesk 1D, a una o tre
  colonne, con o senza intestazione) e `.3dl` (Autodesk/Lustre 3D).
- *Aggiungi LUT* copia il file nel programma, in `software\lut\`; si
  possono anche copiare lì a mano. Un file che non si riesce a leggere viene
  rifiutato con il motivo.
- La scelta resta in `impostazioni.json`: sopravvive a riavvii e
  aggiornamenti.
- Funzionano anche i **profili del programma originale** (`CMMProfiles\*.lut`,
  quelli verso Lab): copiare per esempio `Negative2Lab_P8_neg.lut` in
  `software\lut\` dà la resa di stampa Gretag. Si copiano a mano, non con
  *Aggiungi LUT*: sono file binari. Comprimono i colori molto saturi: meglio
  per la stampa che per i file.

## Fine rullo e STOP EMERGENZA

**Scansiona rullo** è verde e fa anche *Carica*: guide al formato del
rullo, carrello pronto, poi aspetta (fino a 10 minuti) che si inserisca la
pellicola e parte da solo appena il carrello la sente. Se la pellicola era
già stata inserita dopo un *Carica*, parte subito. Con i motori bloccati il
carrello non si prepara e si scansiona quello che c'è in finestra.

Durante il rullo ogni fotogramma compare subito dopo la lettura, in
anteprima ridotta, nel visore e nella striscia (pallino del colore
d'accento: *in elaborazione*). L'elaborazione completa, con allineamento,
pulizia IR, ritaglio e file finale, va avanti in sottofondo mentre la
macchina legge il fotogramma successivo; quando è pronta il pallino diventa
verde. A fine rullo il programma aspetta gli ultimi fotogrammi in
elaborazione prima di chiudere ed espellere.

Mentre il rullo gira, o aspetta la pellicola, diventa **Fine rullo**,
rosso: chiude il rullo appena finito il fotogramma in corso, espelle la
pellicola e lo segna completato. Il tasto resta `Chiusura...` finché il
rullo non è chiuso davvero.

**Rullo tagliato in strisce.** Quando una striscia finisce (il carrello
risponde `ERR_MOVE`), la si espelle, il carrello si riarma subito e si
aspetta la striscia successiva, fino a 10 minuti: basta inserirla. I numeri
continuano da una striscia all'altra; la coda iniziale di ogni striscia non
prende un numero. Quando le strisce sono finite: **Fine rullo**.

**STOP EMERGENZA** (in alto a destra) è per motori incastrati e problemi
meccanici. Non chiede conferma e:

- blocca subito ogni comando alla macchina: non parte più niente, né
  espulsione né riavvolgimento;
- copre tutti gli schermi collegati (monitor e tablet) con l'avviso di
  blocco;
- resta anche se si riavvia il programma o il PC (file
  `C:\MasterflexD\ponte\EMERGENZA.json`).

Il comando che l'SDK sta già eseguendo in quel momento non si interrompe
da qui: se un motore continua a spingere, si spegne la macchina
dall'interruttore.

Si riparte solo con **"Il tecnico ha controllato: riprendi"**, scrivendo il
nome di chi ha controllato. Il nome resta nel diario. Prima di lavorare va
rifatta la calibrazione, che azzera i motori.

I fotogrammi già salvati restano: il rullo interrotto risulta "problema" e,
riaperto, la scansione riprende dal successivo.

## L'archivio degli ordini

È la seconda pagina, in alto a destra: "Archivio". Serve al banco per
ritrovare un ordine, preparare la copia per il cliente, avvisarlo che è
pronto, fare spazio. Usa lo stesso PIN della scansione.

Il registro degli ordini in Excel si riscrive da solo a ogni cambiamento,
nella cartella che si sceglie dalla pagina stessa.

I giorni di un ordine si contano dall'**ultima** volta che ci si è lavorato,
non da quando è stato aperto: un ordine di gennaio scansionato ieri ha un
giorno.

Di serie gli ordini scaduti vengono **segnalati**, non cancellati: i grezzi
sono l'unica cosa che non si rifà. Nel pannello "Registro e archivio" si può
scegliere di far cancellare in automatico i grezzi, oppure grezzi e foto. La
riga dell'ordine non sparisce mai.

Per cancellare a mano ci sono due comandi diversi:

- "Elimina i grezzi / le foto / tutto" toglie i **file** e lascia l'ordine in
  archivio;
- "Elimina questo rullo / l'ordine / il cliente" toglie le **righe**
  dall'archivio, e chiede a parte se cancellare anche i file.

Se un fotogramma mostra una piastrella grigia con una croce, il suo file non
è più sul disco: è stato cancellato da fuori, oppure il disco dell'archivio
non è collegato.

Dettagli in [archivio.md](archivio.md).

## Se il tablet non si collega

- Nove volte su dieci è il firewall. `MASTERFLEX.bat` prova ad aprire la
  porta 8080 da solo, ma la prima volta va lanciato con il tasto destro,
  *Esegui come amministratore*.
- Tablet e PC devono stare sulla stessa rete. Il wifi per gli ospiti spesso
  isola i dispositivi fra loro: usare la rete normale.
- L'indirizzo giusto è quello stampato all'avvio, non `localhost`.

## PIN fisso delle postazioni

Il PIN stampato all'avvio cambia ogni volta. Per le postazioni interne
(tablet, altri PC) c'è anche un **PIN fisso**, scelto da noi:

1. si imposta una volta da Macchina → *Impostazioni macchina* → *PIN fisso
   delle postazioni* (almeno 6 cifre), **Salva**. Il programma conserva solo
   l'impronta cifrata, in `impostazioni.json`: il numero non è scritto da
   nessuna parte, nemmeno nel repository;
2. sulla pagina del PIN di ogni postazione: PIN fisso, spunta **Ricorda il
   PIN fisso su questo dispositivo**, *Entra*. Da lì in poi quel dispositivo
   entra da solo, anche dopo un riavvio del server;
3. per toglierlo da un dispositivo basta cancellare i dati del sito nel
   browser; per cambiarlo a tutti, un PIN fisso nuovo (i dispositivi col
   vecchio tornano a chiederlo).

Il PIN fisso non resta nell'indirizzo: apre la sessione, poi la pagina usa
il PIN dell'avvio. Restano i cinque tentativi sbagliati e mezzo minuto di
blocco. Da usare solo su dispositivi nostri: chi ha in mano un dispositivo
che lo ricorda entra.

## Avvio automatico

Voce **8** (oppure alla fine dell'installazione). Si sceglie il modo di
partenza: completo con motori bloccati, completo con motori attivi, man in
the middle o simulazione. All'accensione parte poi sempre **l'ultimo modo
usato**.

All'accensione il programma parte già da amministratore e **senza la
richiesta di Windows**: lo lancia un'attività dell'Utilità di
pianificazione, "Masterflex D1008", con i privilegi più elevati. La
richiesta di Windows compare una volta sola, al momento di attivarla.
L'attività parte 20 secondi dopo l'accesso, non ha limite di durata e gira
a priorità normale. Nel menu c'è anche "prova adesso", che la lancia
subito come all'accensione.

In modo completo, all'accensione, la chiusura dei programmi originali
aspetta che per 15 secondi non se ne apra nessuno nuovo (al massimo 2
minuti), perché il programma originale si apre da solo poco dopo l'accesso.
Cosa è stato chiuso si legge in `C:\MasterflexD\ponte\log\avvio-AAAAMMGG.log`.
In man in the middle si aspetta invece che il programma originale apra
`PhxScanner.exe`, fino a 10 minuti.

Il vecchio metodo (un `.bat` in Esecuzione automatica, senza diritti) viene
tolto quando si riattiva.

## Il programma originale

A ogni avvio l'interfaccia scrive una pagina di collegamento dentro l'aiuto
del programma originale (`C:\MasterflexD\PhxHelp\Data`), con l'indirizzo e
il PIN del momento. Dal programma originale si apre con il pulsante Aiuto.

Per spegnere stampa e densitometro nel programma originale: voce **9**.
Non toglie componenti e non tocca eseguibili: cambia due voci di
configurazione. Di ogni file tiene una copia intatta con il suffisso
`.prima-di-noi`. Dallo stesso menu si riaccende tutto.

> **Attenzione:** i due programmi non vanno usati insieme. Comandano la
> stessa scheda, e il driver non lo impedisce. Prima si chiude uno, poi si
> apre l'altro.

Il perché di ogni scelta sta in
[programma-originale.md](../software-originale/programma-originale.md).

### Scansionare con l'originale e salvare con filmscan (voce 3)

Serve quando il programma originale acquisisce ma non salva. Il programma
originale comanda la macchina, e un osservatore copia le immagini grezze che
riceve. Filmscan le elabora e le mette nel rullo
([decisione 0007](../decisioni/0007-osservatore-programma-originale.md)).

1. Chiudere l'agente, se è aperto: il programma originale non si
   collegherebbe allo scanner.
2. Avviare il programma originale, **senza** aprire ancora un ordine
   (all'accensione si apre da solo).
3. Voce **3**. Si aprono la finestra "Osservatore programma originale" e
   l'interfaccia, già connessa con il collegamento "programma originale".
4. Nell'interfaccia: ordine e rullo, poi **Scansiona rullo**. L'interfaccia
   resta in ascolto.
5. Nel programma originale: aprire l'ordine e scansionare. A ogni immagine,
   nell'osservatore compare "immagine N copiata" e nell'interfaccia un
   fotogramma nuovo.
6. **STOP** nell'interfaccia chiude il rullo. Ctrl+C nella finestra
   dell'osservatore lo stacca, e il programma originale continua da solo.

Le immagini copiate restano anche in `C:\MasterflexD\ponte\mitm\`, una
coppia `.raw` + `.json` per immagine.

## Tutti i file

| File | Cosa fa |
|---|---|
| `MASTERFLEX.bat` | il menu: l'unico file da lanciare |
| `manutenzione.py` | il lavoro dietro al menu (installazione, aggiornamento, diagnosi...) |
| `collaudo_scanner.py` | i collaudi dello scanner vero |
| `processi.py` | chiude i programmi che partono da `C:\MasterflexD`; `python processi.py` li elenca senza chiudere |
| `run.py` | l'interfaccia web |
| `selftest.py` | il collaudo del programma senza macchina |
| `ponte\agente.py` | l'agente che comanda lo scanner |

## Se pip dice "mesonpy requires at least Python 3.10"

Non riguarda il tuo Python e non si risolve aggiornandolo: su Windows 7 il
3.8 è l'ultimo che si può avere.

Vuol dire che per una libreria non esiste la wheel già pronta per
cp38-win32. Allora pip ha scaricato i sorgenti e prova a compilarli, e il
sistema di compilazione di scipy (meson-python) pretende Python 3.10. Anche
soddisfacendolo servirebbe un compilatore C e Fortran, che su quella
macchina non c'è.

La cura è non lasciare che pip compili:

```
pip install --only-binary=:all: -r requirements.txt
```

Così pip dice subito "questa wheel non esiste" invece di provarci.
`MASTERFLEX.bat` lo fa già.

Se il messaggio esce lo stesso, qualcuno ha alzato una versione in
`requirements.txt` oltre l'ultima disponibile come wheel a 32 bit. Le
versioni da usare sono:

| Libreria | Versione | Perché |
|---|---|---|
| numpy | **1.22.4** | la 1.24.4 ha la wheel ma usa AVX senza controllare la CPU: sulle macchine senza AVX Python si chiude con `c000001d` ([decisione 0003](../decisioni/0003-numpy-1.22.4-cpu-senza-avx.md)) |
| scipy | 1.9.1 | la 1.9.2 smette di pubblicare wheel a 32 bit |
| Pillow | 10.4.0 | |
| tifffile | 2023.7.10 | pura Python |

Sono scritte in `requirements.txt` con il perché di ciascuna e con
l'impronta del file: pip installa esattamente quelle wheel o si ferma. Se c'è
la cartella `.\pacchetti\`, *Installa / ripara* installa da lì senza usare
la rete.

## Senza internet

Lo zip dell'installer porta con sé Python 3.8.10 e tutte le librerie, nella
cartella `pacchetti`: sulla macchina non serve la rete per installare. La
rete serve solo al collegamento remoto (voce **6**), che manda i registri e
prende gli aggiornamenti.

## Avvertenze

- L'interfaccia web non ha cifratura e comanda un motore che tira pellicola.
  Solo su una rete locale fidata, mai su internet.
- Durante i test il percorso pellicola va **vuoto**: il manuale di servizio
  lo ripete in maiuscolo, e ha ragione.
- Prima di toccare l'hardware: immagine bit a bit del disco del PC
  originale. Se si perde, non si rifà.
