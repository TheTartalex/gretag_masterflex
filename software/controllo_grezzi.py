#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Collaudo dai grezzi gia' salvati: colonne del sensore fuori posto e fuoco.

Non tocca la macchina: legge i grezzi dei rulli gia' scansionati
(scansioni/raw, i file .npz) e dice

- quali colonne (e righe) del sensore leggono diverse dalle vicine nello
  stesso punto di ogni fotogramma (filmscan/colonne.py), da confrontare con
  quelle scritte a mano sull'etichetta del carrello;
- quanto e' nitido ogni fotogramma (filmscan/nitidezza.py), e quali sono
  molto piu' morbidi dei compagni.

Uso (MASTERFLEX.bat, voce 4 -> 6, lo lancia con le impostazioni giuste):

    python controllo_grezzi.py                 # l'ultimo rullo con almeno 4 fotogrammi
    python controllo_grezzi.py --rulli 3       # gli ultimi 3, insieme
    python controllo_grezzi.py --cartella D:\\scansioni\\raw --prefisso ORD12_Rullo-1

Il rapporto va anche in software\\log\\collaudi, cosi' entra nello zip dei
registri.
"""

from __future__ import annotations

import argparse
import glob
import io
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

# scritte a mano sull'etichetta del carrello della riserva (SN 60210,
# imager 1488): una o due erano illeggibili. Solo per il confronto.
ETICHETTA = (357, 1338, 1356, 1747, 1829)


def rulli(cartella: str):
    """{prefisso: [file .npz in ordine]} dei grezzi nella cartella: i
    fotogrammi di un rullo si chiamano <ordine>_<rullo>_<NNN>.npz."""
    gruppi = {}
    for p in glob.glob(os.path.join(cartella, "*.npz")):
        nome = os.path.basename(p)[:-4]
        if "_" not in nome or not os.path.exists(p[:-4] + ".json"):
            continue
        pre, num = nome.rsplit("_", 1)
        if not num.isdigit():
            continue
        gruppi.setdefault(pre, []).append(p)
    return dict((k, sorted(v)) for k, v in gruppi.items())


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--impostazioni", default=os.path.join(HERE, "impostazioni.json"))
    ap.add_argument("--cartella", help="cartella dei grezzi (di serie quella delle impostazioni)")
    ap.add_argument("--prefisso", help="solo il rullo con questo prefisso")
    ap.add_argument("--rulli", type=int, default=1, help="quanti rulli, dai piu' recenti")
    a = ap.parse_args(argv)

    from filmscan import colonne, nitidezza
    from filmscan.acquire import RawScan
    from filmscan.config import AppConfig

    if a.cartella:
        cartella = a.cartella
    else:
        cfg = AppConfig.load(a.impostazioni)
        cartella = cfg.raw_dir if os.path.isabs(cfg.raw_dir) else os.path.join(HERE, cfg.raw_dir)
    righe = []

    def scrivi(t=""):
        print(t)
        righe.append(t)

    tutti = rulli(cartella)
    if a.prefisso:
        scelti = [a.prefisso] if a.prefisso in tutti else []
    else:
        adatti = [k for k, v in tutti.items() if len(v) >= colonne.MIN_FOTOGRAMMI]
        adatti.sort(key=lambda k: max(os.path.getmtime(p) for p in tutti[k]), reverse=True)
        scelti = adatti[:max(1, a.rulli)]
    if not scelti:
        print("Nessun rullo con almeno %d fotogrammi in %s" % (colonne.MIN_FOTOGRAMMI, cartella))
        return 1

    scrivi("COLLAUDO DAI GREZZI - colonne del sensore e fuoco - %s" % time.strftime("%d/%m/%Y %H:%M"))
    scrivi("Cartella: %s" % cartella)
    sensore = colonne.ColonneSensore()
    fuoco = nitidezza.FuocoRullo()
    k = 0
    for pre in scelti:
        scrivi()
        scrivi("Rullo %s: %d fotogrammi" % (pre, len(tutti[pre])))
        for p in tutti[pre]:
            k += 1
            try:
                raw = RawScan.load(p)
            except Exception as exc:                    # noqa: BLE001
                scrivi("  %s: non letto (%s)" % (os.path.basename(p), exc))
                continue
            sensore.aggiungi(k, raw)
            piano = raw.planes.get("G") or next(
                (v for c, v in raw.planes.items() if c != "IR"), None)
            m = nitidezza.misura(piano[0], raw.meta.dpi or None) if piano else None
            avviso = fuoco.aggiungi(k, m)
            scrivi("  %-28s nitidezza: %s%s" % (os.path.basename(p)[:-4][-28:],
                                                nitidezza.descrivi(m),
                                                "  <-- " + avviso if avviso else ""))
            del raw

    scrivi()
    corr = sensore.correzione()
    scrivi(colonne.descrivi(corr).capitalize() + ".")
    trovate = set()
    if corr:
        for asse in colonne.ASSI:
            for voci in (corr.get(asse) or {}).values():
                trovate.update(int(v[0]) for v in voci)
    scrivi("Etichetta del carrello: %s" % ", ".join(str(c) for c in ETICHETTA))
    scrivi("  trovate anche qui:  %s" % (", ".join(str(c) for c in sorted(trovate & set(ETICHETTA))) or "nessuna"))
    scrivi("  solo sull'etichetta: %s" % (", ".join(str(c) for c in sorted(set(ETICHETTA) - trovate)) or "nessuna"))
    scrivi("  solo qui:            %s" % (", ".join(str(c) for c in sorted(trovate - set(ETICHETTA))) or "nessuna"))
    scrivi("  (se l'etichetta c'e' e qui no, l'SDK le nasconde gia' da solo)")
    r = fuoco.riepilogo()
    scrivi("Fuoco: mediana %s, %d fotogrammi con dettaglio fino al pixel%s." % (
        "%.2f cicli/pixel" % r["mediana"] if r["mediana"] else "non misurata", r["pieni"],
        ("; piu' morbidi degli altri: %s" % ", ".join(str(n) for n in r["morbidi"]))
        if r["morbidi"] else ""))

    try:
        from filmscan.registri import sottocartella
        dest = os.path.join(sottocartella("collaudi"),
                            "colonne-fuoco-%s.txt" % time.strftime("%Y%m%d-%H%M%S"))
        with io.open(dest, "w", encoding="utf-8") as f:
            f.write("\n".join(righe) + "\n")
        print("\nRapporto: %s" % dest)
    except OSError as exc:
        print("\nRapporto non salvato: %s" % exc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
