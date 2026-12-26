# -*- coding: utf-8 -*-
"""
Controllo del fuoco: quanto e' nitido davvero un fotogramma, dal suo stesso
dettaglio, senza mire ne' bordi.

Il metodo viene da optiscan135 (picture/sharpness.py, licenza MIT, (c) 2026
sasha_nordiclab, https://github.com/sasha-nordiclab/optiscan135), con gli
stessi numeri. La grana e il dettaglio della pellicola arrivano al sensore
attraverso l'ottica: lo spettro dell'immagine scende dove l'ottica smette di
passare dettaglio, e sotto il rumore del sensore non scende piu'. Il "taglio"
e' la frequenza dove lo spettro incontra quel fondo:

1. canale verde, ritaglio centrale (al piu' RITAGLIO pixel), in densita'
   (log), cosi' la grana e' un segnale uniforme;
2. tessere di TESSERA x TESSERA a meta' passo, finestra di Hann, spettri di
   potenza mediati;
3. per ognuno dei due assi uno spettro a una dimensione (le frequenze basse
   dell'altro asse mediate), smussato;
4. fondo = potenza media da FONDO_DA a 0,5 cicli per pixel;
5. taglio = la prima frequenza, salendo da MINIMA, dove la potenza scende
   sotto FATTORE volte il fondo e ci resta per TENUTA campioni.

Stato: "taglio" (trovato), "pieno" (il dettaglio arriva fino al pixel: non e'
l'ottica a limitare, il fuoco e' a posto), "nessuno" (solo rumore, o niente
nell'immagine), "piatto", "piccolo".

Dice cosa ha dato lo scanner su QUEL fotogramma, non cosa teneva la
pellicola: un fotogramma senza dettaglio fine (mosso, sfocato in macchina,
cielo) si legge morbido. Per questo il servizio non giudica il numero da
solo ma lo confronta con gli altri fotogrammi del rullo (FuocoRullo): un
fotogramma molto piu' morbido dei compagni e' il segno di un fuoco andato
storto o di una pellicola non piana nel pressore. E' una misura, non una
correzione: non cambia niente nell'immagine.

Memoria: un ritaglio di 1024x1024 e tessere da 256 (FFT di una fila di
tessere alla volta, qualche MB): niente FFT a piena risoluzione, che sul
processo a 32 bit fa danni (software/CLAUDE.md).
"""

from __future__ import annotations

import threading
from typing import Dict, List, Optional

import numpy as np

RITAGLIO = 1024
TESSERA = 256
BANDA = 6           # frequenze basse dell'altro asse mediate (0,023 cicli/pixel)
SMUSSO = 5          # campioni della media mobile
FONDO_DA = 0.45     # cicli per pixel
FATTORE = 2.0
MINIMA = 0.03       # cicli per pixel dove parte la ricerca
TENUTA = 3          # campioni che devono restare sotto FATTORE x fondo
MINIMO = 1e-12

# FuocoRullo: un fotogramma con il dettaglio sotto MORBIDO volte la mediana
# degli altri e' da guardare. Dalla quarta misura in poi.
MORBIDO = 0.7
MIN_CONFRONTO = 4


def _potenza(piano: np.ndarray, tessera: int) -> Optional[np.ndarray]:
    h, w = piano.shape
    if h < tessera or w < tessera:
        return None
    finestra = np.outer(np.hanning(tessera), np.hanning(tessera)).astype(np.float32)
    passo = tessera // 2
    totale, n = 0.0, 0
    for y in range(0, h - tessera + 1, passo):
        fila = np.stack([piano[y:y + tessera, x:x + tessera]
                         for x in range(0, w - tessera + 1, passo)])
        fila = fila - fila.mean(axis=(1, 2), keepdims=True)
        totale = totale + (np.abs(np.fft.rfft2(fila * finestra)) ** 2).sum(axis=0)
        n += len(fila)
    return totale / n


def _smussa(v: np.ndarray, largo: int = SMUSSO) -> np.ndarray:
    k = np.ones(largo) / largo
    pad = np.concatenate([np.full(largo // 2, v[0]), v, np.full(largo // 2, v[-1])])
    return np.convolve(pad, k, mode="valid")


def _spettri(p: np.ndarray):
    """(frequenze, spettro lungo le righe = orizzontale, spettro lungo le
    colonne = verticale) dalla potenza a due dimensioni."""
    t = p.shape[0]
    f = np.arange(t // 2 + 1) / t
    basse = np.abs(np.fft.fftfreq(t)) <= (BANDA / t)
    orizzontale = p[basse].mean(axis=0)
    lungo_righe = p[:, :BANDA + 1].mean(axis=1)
    ordine = np.abs(np.fft.fftfreq(t) * t).astype(int)
    verticale = np.zeros(t // 2 + 1)
    conta = np.zeros(t // 2 + 1)
    np.add.at(verticale, ordine, lungo_righe)
    np.add.at(conta, ordine, 1)
    return f, _smussa(orizzontale), _smussa(verticale / conta)


def _taglio(f: np.ndarray, s: np.ndarray) -> Dict[str, object]:
    fondo = float(s[f >= FONDO_DA].mean())
    if s.max() <= MINIMO or fondo <= MINIMO:
        return {"stato": "piatto", "taglio": None}
    da = int(np.searchsorted(f, MINIMA))
    a = int(np.searchsorted(f, FONDO_DA))
    sopra = s >= FATTORE * fondo
    if not sopra[da]:
        return {"stato": "nessuno", "taglio": None}
    for i in range(da, a):
        if i + TENUTA <= len(s) and not sopra[i:i + TENUTA].any():
            return {"stato": "taglio", "taglio": round(float(f[i - 1]), 4)}
    return {"stato": "pieno", "taglio": 0.5}


def misura(piano: np.ndarray, dpi: Optional[float] = None) -> Dict[str, object]:
    """La nitidezza di un piano (di solito il verde del grezzo, prima
    dell'allineamento: l'interpolazione la ammorbidirebbe). `taglio` e' il
    minore dei due assi in cicli per pixel (0,5 = fino al pixel); con `dpi`
    anche `dettaglio_dpi`, la risoluzione che l'immagine porta davvero."""
    h, w = piano.shape[:2]
    lato_h, lato_w = min(RITAGLIO, h), min(RITAGLIO, w)
    y0, x0 = (h - lato_h) // 2, (w - lato_w) // 2
    p = np.log(np.clip(np.asarray(piano[y0:y0 + lato_h, x0:x0 + lato_w],
                                  dtype=np.float32), 1e-5, None))
    tessera = TESSERA if min(p.shape) >= 2 * TESSERA else TESSERA // 2
    pot = _potenza(p, tessera)
    if pot is None:
        return {"stato": "piccolo", "taglio": None, "assi": {}}
    f, oriz, vert = _spettri(pot)
    assi = {"orizzontale": _taglio(f, oriz), "verticale": _taglio(f, vert)}
    tagli = [a["taglio"] for a in assi.values() if a["taglio"] is not None]
    stati = [a["stato"] for a in assi.values()]
    if "taglio" in stati:
        stato = "taglio"
    elif all(s == "pieno" for s in stati):
        stato = "pieno"
    else:
        stato = stati[0] if len(set(stati)) == 1 else "nessuno"
    out: Dict[str, object] = {"stato": stato, "taglio": min(tagli) if tagli else None,
                              "assi": assi}
    if dpi and out["taglio"] is not None:
        out["dettaglio_dpi"] = int(round(float(out["taglio"]) / 0.5 * float(dpi)))
    return out


def descrivi(m: Optional[Dict[str, object]]) -> str:
    if not m:
        return "non misurata"
    if m.get("stato") == "pieno":
        return "dettaglio fino al pixel"
    if m.get("stato") == "taglio":
        testo = "dettaglio fino a %.2f cicli/pixel" % float(m["taglio"])
        if m.get("dettaglio_dpi"):
            testo += " (~%d dpi)" % int(m["dettaglio_dpi"])
        return testo
    return {"nessuno": "solo rumore", "piatto": "immagine piatta",
            "piccolo": "fotogramma troppo piccolo"}.get(str(m.get("stato")), "non misurata")


class FuocoRullo(object):
    """Le misure di nitidezza di un rullo, per trovare i fotogrammi molto
    piu' morbidi dei compagni. Thread-safe."""

    def __init__(self):
        self._lock = threading.Lock()
        self._misure: Dict[int, Dict[str, object]] = {}

    @staticmethod
    def _valore(m: Optional[Dict[str, object]]) -> Optional[float]:
        if not m or m.get("stato") not in ("taglio", "pieno") or m.get("taglio") is None:
            return None
        return float(m["taglio"])

    def aggiungi(self, numero: int, m: Optional[Dict[str, object]]) -> Optional[str]:
        """Registra la misura; ritorna un avviso se il fotogramma e' molto piu'
        morbido della mediana degli altri (con almeno MIN_CONFRONTO misure)."""
        if not m:
            return None
        with self._lock:
            self._misure[int(numero)] = m
            v = self._valore(m)
            altri = [self._valore(x) for n, x in self._misure.items() if n != int(numero)]
            altri = [x for x in altri if x is not None]
        if v is None or len(altri) < MIN_CONFRONTO - 1:
            return None
        mediana = float(np.median(altri))
        if v < MORBIDO * mediana:
            return ("nitidezza %.2f contro %.2f dei compagni: fuoco andato storto "
                    "o pellicola non piana?" % (v, mediana))
        return None

    def riepilogo(self) -> Dict[str, object]:
        with self._lock:
            valori = dict((n, self._valore(m)) for n, m in self._misure.items())
            stati = dict((n, m.get("stato")) for n, m in self._misure.items())
        buoni = [v for v in valori.values() if v is not None]
        mediana = float(np.median(buoni)) if buoni else None
        morbidi: List[int] = []
        if mediana and len(buoni) >= MIN_CONFRONTO:
            morbidi = sorted(n for n, v in valori.items()
                             if v is not None and v < MORBIDO * mediana)
        return {"fotogrammi": len(valori), "mediana": mediana,
                "pieni": sum(1 for s in stati.values() if s == "pieno"),
                "morbidi": morbidi,
                "per_fotogramma": dict((str(n), v) for n, v in sorted(valori.items()))}
