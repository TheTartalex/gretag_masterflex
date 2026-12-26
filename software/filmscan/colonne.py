# -*- coding: utf-8 -*-
"""
Colonne (e righe) del sensore fuori posto, trovate sui fotogrammi del rullo.

Il problema: sull'etichetta del carrello sono scritte a mano alcune colonne
difettose del CCD (357, 1356, 1829, 1338, 1747 e una o due illeggibili; vedi
documentazione/stato.md). Non sappiamo se l'SDK le nasconde gia' da solo. Un
pixel del sensore che legge un po' piu' chiaro o piu' scuro dei vicini, o
che e' morto, disegna una riga dritta nello stesso punto di OGNI fotogramma;
dopo l'inversione si vede come un filo sottile nei cieli e nelle pareti.

L'idea viene da optiscan135 (picture/stripes.py, licenza MIT, (c) 2026
sasha_nordiclab, https://github.com/sasha-nordiclab/optiscan135): un difetto
del sensore c'e' in tutto il passaggio, l'immagine no. Loro hanno un sensore
lineare e confrontano blocchi di righe; il nostro sensore e' un'area
(2100x1400) e i "blocchi" sono i fotogrammi del rullo:

1. per ogni fotogramma e canale, in densita' (log), il livello medio di ogni
   colonna confrontato con quello dei vicini (VICINI per parte, saltando i
   SALTO accanto: un difetto puo' essere largo un paio di pixel), in quattro
   fasce dall'alto in basso, e la mediana delle fasce: un palo o il bordo di
   una casa stanno in una fascia o due e cadono;
2. sul rullo, la mediana dei fotogrammi: l'immagine cambia da uno all'altro,
   il sensore no;
3. si tiene solo cio' che e' (a) netto rispetto al rumore delle altre
   colonne, (b) largo al piu' LARGHEZZA_MAX pixel, con lo stesso segno,
   (c) presente allo stesso modo in almeno COSTANZA dei fotogrammi. Il (b)
   scarta i bordi netti (il passaggio fra due livelli da' due pezzi di segno
   opposto, attaccati); il (c) scarta un graffio lungo la pellicola, che da un
   fotogramma all'altro si sposta di qualche pixel perche' la pellicola balla
   di lato (un pixel sono 16 um sul 135).

Correzione: un guadagno per la colonna se sbaglia di meno del 5%; oltre e'
morta, calda o bloccata, e si ridisegna dalle colonne buone accanto. Va fatta
sui piani del grezzo, PRIMA dell'allineamento (che sposta i canali di
frazioni di pixel e allargherebbe la riga) e prima del Digital ICE: nell'IR
una colonna guasta sembra un graffio lungo tutto il fotogramma, e l'ICE
"ripara" la colonna intera.

Si cercano anche le righe, con le stesse regole: non sappiamo per certo in
che verso il grezzo tiene il sensore. I numeri trovati vanno nel diario del
rullo: e' cosi' che si confrontano con l'etichetta.

Il grezzo non si tocca mai (regola 2 dell'architettura): la correzione e'
un passo dell'elaborazione, e si puo' spegnere (colonne_sensore in
impostazioni.json).
"""

from __future__ import annotations

import json
import os
import threading
import time
from typing import Dict, List, Optional, Tuple

import numpy as np

VICINI = 15            # pixel per parte che fanno il livello dei vicini
SALTO = 2              # pixel accanto lasciati fuori dai vicini
BORDO = 20             # pixel ai lati del piano lasciati stare
FASCE = 4              # fasce dall'alto in basso di un fotogramma
PASSO = 4              # si legge una riga (o colonna) ogni PASSO: basta, e costa poco
MIN_FOTOGRAMMI = 4     # sotto, niente stima dal rullo (resta la memoria)
MAX_FOTOGRAMMI = 60    # oltre non serve: la mediana e' gia' ferma
SOGLIA_MIN = 0.006     # in log: 0,6% di luce. Sotto non si vede e non si tocca
SIGMA = 6.0            # quante volte il rumore delle altre colonne
LARGHEZZA_MAX = 3      # pixel: piu' largo e' un bordo o un graffio
COSTANZA = 0.75        # quota di fotogrammi in cui la colonna c'e' allo stesso modo
TOLLERANZA = 0.4       # scarto ammesso dalla mediana, in frazione del difetto
GUADAGNO_MAX = 0.05    # oltre il 5% non e' un guadagno: si ridisegna
ASSI = ("colonne", "righe")
FILE_MEMORIA = "colonne_sensore.json"


def _vicini(v: np.ndarray, vicini: int = VICINI, salto: int = SALTO) -> np.ndarray:
    """Media lungo l'ultimo asse dei `vicini` valori per parte, senza il valore
    stesso e i `salto` accanto; ai bordi si ripete l'ultimo. Una mediana mobile
    con dentro il valore stesso, su un pendio, restituirebbe il valore e il
    difetto con lui (optiscan135, stripes.smooth)."""
    n = v.shape[-1]
    pad = [(0, 0)] * (v.ndim - 1) + [(vicini, vicini)]
    p = np.pad(v.astype(np.float64), pad, mode="edge")
    tot = np.concatenate([np.zeros(p.shape[:-1] + (1,)), np.cumsum(p, axis=-1)], axis=-1)
    largo = tot[..., 2 * vicini + 1:2 * vicini + 1 + n] - tot[..., :n]
    vicino = (tot[..., vicini + salto + 1:vicini + salto + 1 + n]
              - tot[..., vicini - salto:vicini - salto + n])
    return (largo - vicino) / (2 * (vicini - salto))


def profilo(piano: np.ndarray) -> Dict[str, np.ndarray]:
    """Per un piano (righe x colonne, trasmittanza o conteggi): quanto ogni
    colonna e ogni riga legge piu' chiaro dei vicini, in log, mediana delle
    FASCE. float32, lungo quanto le colonne e quanto le righe."""
    h, w = piano.shape[:2]
    out: Dict[str, np.ndarray] = {}
    # colonne: righe lette a passi, in FASCE dall'alto in basso
    sub = np.log(np.clip(np.asarray(piano[::PASSO], dtype=np.float32), 1e-5, None))
    fasce = np.array_split(np.arange(sub.shape[0]), FASCE)
    livelli = np.stack([sub[f].mean(axis=0) for f in fasce if len(f)])
    out["colonne"] = np.median(livelli - _vicini(livelli), axis=0).astype(np.float32)
    # righe: colonne lette a passi, in FASCE da sinistra a destra
    sub = np.log(np.clip(np.asarray(piano[:, ::PASSO], dtype=np.float32), 1e-5, None))
    fasce = np.array_split(np.arange(sub.shape[1]), FASCE)
    livelli = np.stack([sub[:, f].mean(axis=1) for f in fasce if len(f)])
    out["righe"] = np.median(livelli - _vicini(livelli), axis=0).astype(np.float32)
    return out


def _tratti(si: np.ndarray) -> List[Tuple[int, int]]:
    """[(primo, dopo)] dei tratti di True."""
    bordi = np.flatnonzero(np.diff(np.concatenate([[0], si.astype(np.int8), [0]])))
    return [(int(a), int(b)) for a, b in bordi.reshape(-1, 2)]


def trova(profili: np.ndarray) -> List[List[object]]:
    """Dai profili di un canale e di un asse (fotogrammi x lunghezza): le
    colonne fuori posto, [[indice, guadagno o None se da ridisegnare,
    scarto in %]]. Vuoto se i fotogrammi sono troppo pochi."""
    n, lung = profili.shape
    if n < MIN_FOTOGRAMMI or lung <= 2 * BORDO + 2 * VICINI:
        return []
    med = np.median(profili, axis=0)
    dentro = med[BORDO:lung - BORDO]
    sigma = 1.4826 * float(np.median(np.abs(dentro - np.median(dentro))))
    soglia = max(SOGLIA_MIN, SIGMA * sigma)
    fuori = np.abs(med) > soglia
    fuori[:BORDO] = False
    fuori[lung - BORDO:] = False
    trovate: List[List[object]] = []
    for a, b in _tratti(fuori):
        if b - a > LARGHEZZA_MAX:
            continue
        segni = np.sign(med[a:b])
        if not (segni == segni[0]).all():
            continue                    # un bordo netto: due pezzi di segno opposto
        for i in range(a, b):
            m = float(med[i])
            uguali = ((np.sign(profili[:, i]) == np.sign(m))
                      & (np.abs(profili[:, i] - m) <= TOLLERANZA * abs(m)))
            if float(uguali.mean()) < COSTANZA:
                continue                # c'e' in pochi fotogrammi: e' la pellicola
            g = float(np.exp(-m))
            trovate.append([i, round(g, 5) if abs(g - 1.0) <= GUADAGNO_MAX else None,
                            round((float(np.exp(m)) - 1.0) * 100.0, 1)])
    return trovate


def applica(planes: Dict[str, np.ndarray], corr: Optional[Dict[str, object]]
            ) -> Tuple[Dict[str, np.ndarray], int]:
    """I piani con le colonne e le righe di `corr` corrette: copie dei piani
    toccati, gli altri come sono (il grezzo resta intatto). Ritorna anche
    quante colonne/righe sono state corrette. Niente se la forma del piano non
    e' quella della correzione (un'altra finestra del sensore)."""
    if not corr:
        return planes, 0
    forma = list(corr.get("forma") or [])
    out = dict(planes)
    fatte = 0
    for asse in ASSI:
        per_canale = corr.get(asse) or {}
        for ch, voci in per_canale.items():
            p = out.get(ch)
            if p is None or not voci or list(p.shape[:2]) != forma:
                continue
            p = np.array(p, dtype=np.float32)       # copia: il grezzo non si tocca
            v = p if asse == "colonne" else p.T     # vista: si lavora sulle colonne
            lung = v.shape[1]
            morte = np.zeros(lung, dtype=bool)
            for voce in voci:
                i, g = int(voce[0]), voce[1]
                if not 0 <= i < lung:
                    continue
                if g is None:
                    morte[i] = True
                else:
                    v[:, i] *= np.float32(g)
                fatte += 1
            if morte.any():
                buone = np.flatnonzero(~morte)
                if len(buone) >= 2:
                    for a, b in _tratti(morte):
                        sx = a - 1 if a > 0 else b
                        dx = b if b < lung else a - 1
                        quota = (np.arange(1, b - a + 1, dtype=np.float32) / (b - a + 1))[None, :]
                        v[:, a:b] = v[:, sx:sx + 1] * (1 - quota) + v[:, dx:dx + 1] * quota
            out[ch] = p
    return out, fatte


def descrivi(corr: Optional[Dict[str, object]]) -> str:
    """Una riga per il diario: cosa e' stato trovato, per asse e canale."""
    if not corr:
        return "colonne del sensore: non misurate"
    pezzi = []
    for asse in ASSI:
        for ch, voci in sorted((corr.get(asse) or {}).items()):
            if voci:
                pezzi.append("%s %s: %s" % (asse, ch, ", ".join(
                    "%d (%s)" % (v[0], "da ridisegnare" if v[1] is None
                                 else "%+.1f%%" % v[2]) for v in voci)))
    fonte = ("su %d fotogrammi" % corr.get("fotogrammi", 0)
             if corr.get("fonte") == "rullo" else "dalla memoria della macchina")
    if not pezzi:
        return "colonne del sensore: nessuna fuori posto (%s)" % fonte
    return "colonne del sensore (%s): %s" % (fonte, "; ".join(pezzi))


class ColonneSensore(object):
    """I profili dei fotogrammi di un rullo e la correzione che ne viene.

    Thread-safe: la alimenta il ciclo di lettura (profilo costa qualche decina
    di millisecondi: righe e colonne lette a passi) e la legge il thread di
    elaborazione. `memoria`: l'ultima correzione salvata sulla macchina, che
    vale per i rulli troppo corti per misurarne una."""

    def __init__(self, memoria: Optional[Dict[str, object]] = None):
        self._lock = threading.Lock()
        self._profili: Dict[int, Dict[str, Dict[str, np.ndarray]]] = {}
        self._forma: Optional[List[int]] = None
        self._memoria = memoria or None
        self._corr: Optional[Dict[str, object]] = None
        self._sporco = True

    def aggiungi(self, numero: int, raw) -> None:
        try:
            piani = dict((ch, pila[0]) for ch, pila in raw.planes.items() if pila)
        except Exception:                               # noqa: BLE001
            return
        if not piani:
            return
        forma = [int(x) for x in next(iter(piani.values())).shape[:2]]
        with self._lock:
            if self._forma is None:
                self._forma = forma
            if forma != self._forma or len(self._profili) >= MAX_FOTOGRAMMI:
                return              # un'altra finestra del sensore, o abbastanza
        prof = {}
        try:
            for ch, p in piani.items():
                if list(p.shape[:2]) == forma:
                    prof[ch] = profilo(p)
        except Exception:                               # noqa: BLE001
            # gira nel ciclo di lettura: una misura in meno, mai un
            # fotogramma perso (MemoryError sul processo a 32 bit)
            return
        with self._lock:
            self._profili[int(numero)] = prof
            self._sporco = True

    def __len__(self) -> int:
        return len(self._profili)

    def correzione(self) -> Optional[Dict[str, object]]:
        """{"forma", "colonne": {canale: [[i, g, %]]}, "righe": {...},
        "fotogrammi", "fonte": "rullo" | "memoria"}, o None."""
        with self._lock:
            if not self._sporco:
                return self._corr
            self._sporco = False
            if len(self._profili) < MIN_FOTOGRAMMI:
                mem = self._memoria
                if mem and (self._forma is None or list(mem.get("forma") or []) == self._forma):
                    self._corr = dict(mem, fonte="memoria")
                else:
                    self._corr = None
                return self._corr
            canali = sorted(set().union(*[set(p) for p in self._profili.values()]))
            corr: Dict[str, object] = {"forma": list(self._forma or []),
                                       "fotogrammi": len(self._profili), "fonte": "rullo"}
            for asse in ASSI:
                corr[asse] = {}
                for ch in canali:
                    righe = [p[ch][asse] for p in self._profili.values() if ch in p]
                    voci = trova(np.stack(righe)) if righe else []
                    if voci:
                        corr[asse][ch] = voci
            self._corr = corr
            return corr


# --- memoria della macchina ----------------------------------------------
# I difetti sono del sensore, non della pellicola: l'ultima correzione
# misurata su un rullo vale anche per il prossimo, finche' quello non ne ha
# abbastanza di suoi.

def leggi_memoria(cartella: str) -> Optional[Dict[str, object]]:
    try:
        with open(os.path.join(cartella, FILE_MEMORIA), encoding="utf-8") as f:
            dati = json.load(f)
        return dati.get("correzione") or None
    except (IOError, OSError, ValueError):
        return None


def salva_memoria(cartella: str, corr: Optional[Dict[str, object]]) -> bool:
    """Salva una correzione misurata sul rullo (non quella presa dalla
    memoria, che non aggiunge niente)."""
    if not corr or corr.get("fonte") != "rullo":
        return False
    percorso = os.path.join(cartella, FILE_MEMORIA)
    try:
        with open(percorso + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"aggiornato": time.strftime("%Y-%m-%d %H:%M:%S"),
                       "correzione": corr}, f, indent=1)
        os.replace(percorso + ".tmp", percorso)
        return True
    except (IOError, OSError):
        return False
