# -*- coding: utf-8 -*-
"""
Aggiornamenti dalle versioni pubblicate su GitHub, con l'installer.

La logica viene da LanUSB (crates/lanusb-core/src/update.rs e
crates/lanusb/src/updater.rs, dello stesso autore), riscritta qui con la
sola libreria standard, perche' deve funzionare anche quando le librerie
mancano (e' la strada per ripararle):

- le versioni sono le release del repository del codice, con il tag
  vX.Y.Z; ogni release porta l'installer Masterflex-Setup-X.Y.Z.exe e
  SHA256SUMS.txt (li fa .github/workflows/installer.yml dal tag);
- si prende la release piu' recente che non sia una bozza (e non una
  versione di prova, se non lo si chiede), la si confronta con quella
  installata (versione.json, scritto dall'installer);
- si scarica l'installer, si controlla l'impronta SHA-256 con
  SHA256SUMS.txt, e lo si lancia senza finestre: /S /UPDATE tiene ordini,
  scansioni, impostazioni e la cartella del programma;
- una versione che non si e' installata non si riprova da sola
  (aggiornamenti.json, "fallita"), finche' non ne esce un'altra o non la si
  chiede col tasto.

Quando sul repository non c'e' ancora nessuna release, remoto.py continua
come prima: l'ultimo commit del ramo main. Le release le crea chi segue la
macchina (un tag vX.Y.Z): sulla riserva arriva cio' che e' pubblicato come
versione, non ogni commit.

    python aggiornamenti.py stato              versione installata e ultima pubblicata
    python aggiornamenti.py stato --breve      una riga per Masterflex.exe
    python aggiornamenti.py installa [--anche-fallita]
"""

from __future__ import print_function

import argparse
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import time

QUI = os.path.dirname(os.path.abspath(__file__))
STATO = os.path.join(QUI, "aggiornamenti.json")
SCARICATI = os.path.join(QUI, "backup", "_aggiornamenti")
SETUP = "Masterflex-Setup-%s.exe"
SOMME = "SHA256SUMS.txt"
ATTESA_INSTALLER = 30 * 60      # s: oltre, l'installer e' rimasto appeso (UAC senza nessuno davanti)


# --- versioni ----------------------------------------------------------------

def versione(testo):
    """"v1.2.3", "1.2", "v1.2.3-rc1" -> (1, 2, 3); None se non e' una versione."""
    m = re.match(r"^\s*[vV]?(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:[-+].*)?\s*$", str(testo or ""))
    if not m:
        return None
    return tuple(int(x or 0) for x in m.groups())


def testo(v):
    return "%d.%d.%d" % tuple(v) if v else "?"


def installata():
    """La versione installata (tupla) o None: la scrive l'installer in
    versione.json; un'installazione fatta dal ramo main non ne ha."""
    try:
        with io.open(os.path.join(QUI, "versione.json"), encoding="utf-8") as f:
            return versione(json.load(f).get("versione"))
    except (IOError, OSError, ValueError, AttributeError):
        return None


# --- stato -------------------------------------------------------------------

def leggi_stato():
    try:
        with io.open(STATO, encoding="utf-8") as f:
            return json.load(f)
    except (IOError, OSError, ValueError):
        return {}


def scrivi_stato(**voci):
    s = leggi_stato()
    s.update(voci)
    try:
        with io.open(STATO + ".tmp", "w", encoding="utf-8") as f:
            f.write(json.dumps(s, indent=1, ensure_ascii=False))
        os.replace(STATO + ".tmp", STATO)
    except (IOError, OSError):
        pass
    return s


def all_avvio():
    """L'aggiornamento si installa da solo all'avvio del programma? Di serie
    si'; lo si spegne dal pannello Macchina ("chiedi": si installa solo col
    tasto)."""
    return leggi_stato().get("modo", "automatico") != "chiedi"


# --- release -----------------------------------------------------------------

def rilasci(elenco, prove=False):
    """Dalla risposta di GET /repos/{repo}/releases: le release valide,
    [{"versione", "tag", "note", "prova", "allegati": {nome: url}}]. Niente
    bozze; le versioni di prova solo con `prove`."""
    out = []
    for r in elenco if isinstance(elenco, list) else [elenco]:
        if not isinstance(r, dict) or r.get("draft"):
            continue
        if r.get("prerelease") and not prove:
            continue
        v = versione(r.get("tag_name"))
        if v is None:
            continue
        allegati = dict((a.get("name"), a.get("browser_download_url"))
                        for a in r.get("assets") or [] if a.get("name"))
        out.append({"versione": v, "tag": r.get("tag_name"), "note": r.get("body") or "",
                    "prova": bool(r.get("prerelease")), "allegati": allegati})
    return out


def ultima(elenco, prove=False):
    validi = rilasci(elenco, prove)
    return max(validi, key=lambda r: r["versione"]) if validi else None


def somme(testo_somme):
    """SHA256SUMS.txt (formato di sha256sum) -> {nome: impronta}."""
    out = {}
    for riga in testo_somme.splitlines():
        p = riga.split()
        if len(p) >= 2 and len(p[0]) == 64 and all(c in "0123456789abcdefABCDEF" for c in p[0]):
            out[p[1].lstrip("*")] = p[0].lower()
    return out


def decidi(attuale, rel, fallita=None):
    """Da installare? Si' se la release e' piu' nuova di quella installata
    (o se di versioni installate non se ne conoscono: installazione dal ramo
    main) e non e' quella appena fallita."""
    if rel is None:
        return False
    if fallita and versione(fallita) == rel["versione"]:
        return False
    return attuale is None or rel["versione"] > attuale


# --- rete --------------------------------------------------------------------

def _rete():
    import remoto
    return remoto


def _scarica(url, timeout=600):
    """Un allegato pubblico. Senza token: l'indirizzo rimanda a un server di
    file che rifiuta l'intestazione di GitHub (e il repository e' pubblico)."""
    from urllib.request import Request, urlopen
    r = Request(url, headers={"User-Agent": "masterflex-d1008"})
    return urlopen(r, timeout=timeout, context=_rete()._contesto()).read()


def cerca(cfg):
    """L'ultima release valida del repository del codice, o None se non ce
    ne sono (allora si resta agli aggiornamenti dal ramo)."""
    elenco = _rete()._richiesta(cfg, "GET", "/repos/%s/releases?per_page=30" % cfg["repo_codice"])
    return ultima(elenco, bool(cfg.get("versioni_prova")))


def controlla(cfg, rel=None):
    """Come remoto.controlla, per le release: {"tipo": "versione",
    "disponibile", "remota": {"breve", "messaggio", "tag"}, "installata"}."""
    rel = rel if rel is not None else cerca(cfg)
    if rel is None:
        return None
    attuale = installata()
    st = leggi_stato()
    note = (rel["note"].strip().splitlines() or [""])[0][:200]
    esito = {"tipo": "versione",
             "disponibile": decidi(attuale, rel, st.get("fallita")),
             "remota": {"breve": testo(rel["versione"]), "messaggio": note, "tag": rel["tag"]},
             "installata": testo(attuale) if attuale else "",
             "fallita": st.get("fallita") or "",
             "controllato": time.strftime("%Y-%m-%d %H:%M")}
    scrivi_stato(ultimo_controllo=esito["controllato"], ultima=esito["remota"])
    return esito


def scarica(rel, scrivi=print):
    """L'installer della release, controllato con SHA256SUMS.txt. Ritorna il
    percorso. Un file che non torna non si tiene."""
    v = testo(rel["versione"])
    nome = SETUP % v
    url, url_somme = rel["allegati"].get(nome), rel["allegati"].get(SOMME)
    if not url or not url_somme:
        raise RuntimeError("la release %s non ha %s e %s" % (rel["tag"], nome, SOMME))
    impronta = somme(_scarica(url_somme, 60).decode("utf-8", "replace")).get(nome)
    if not impronta:
        raise RuntimeError("%s non e' in %s" % (nome, SOMME))
    if not os.path.isdir(SCARICATI):
        os.makedirs(SCARICATI)
    percorso = os.path.join(SCARICATI, nome)
    if os.path.exists(percorso) and _sha256(percorso) == impronta:
        scrivi("Installer %s gia' scaricato e controllato." % v)
        return percorso
    scrivi("Scarico %s..." % nome)
    dati = _scarica(url)
    if hashlib.sha256(dati).hexdigest() != impronta:
        raise RuntimeError("l'impronta di %s non torna con %s: file scartato" % (nome, SOMME))
    with open(percorso + ".tmp", "wb") as f:
        f.write(dati)
    os.replace(percorso + ".tmp", percorso)
    scrivi("Installer %s scaricato, impronta SHA-256 controllata." % v)
    return percorso


def _sha256(percorso):
    h = hashlib.sha256()
    with open(percorso, "rb") as f:
        for pezzo in iter(lambda: f.read(1 << 20), b""):
            h.update(pezzo)
    return h.hexdigest()


def lancia_installer(percorso, attesa=ATTESA_INSTALLER):
    """L'installer senza finestre, nella cartella di questo programma, e se ne
    aspetta la fine. /UPDATE: tiene dati e impostazioni, non chiede niente,
    non tocca MASTERFLEX.bat in uso (arriva come .nuovo, lo scambia il
    riavvio). Ritorna il codice d'uscita."""
    cmd = [percorso, "/S", "/UPDATE", "/D=" + QUI]     # /D va per ultimo e senza virgolette
    kw = {}
    if os.name == "nt":
        kw["creationflags"] = 0x08000000                # CREATE_NO_WINDOW
    p = subprocess.Popen(cmd, cwd=os.path.dirname(percorso), **kw)
    t0 = time.time()
    while p.poll() is None:
        if time.time() - t0 > attesa:
            raise RuntimeError("l'installer non ha finito in %d minuti (richiesta di "
                               "Windows senza risposta?)" % (attesa // 60))
        time.sleep(1.0)
    return p.returncode


def installa(cfg, rel=None, anche_fallita=False, scrivi=print):
    """Scarica, controlla e installa l'ultima release. Ritorna la versione
    installata (testo). Se non riesce, la segna come fallita: non la si
    riprova da sola."""
    rel = rel if rel is not None else cerca(cfg)
    if rel is None:
        raise RuntimeError("nessuna versione pubblicata")
    v = testo(rel["versione"])
    if not anche_fallita and not decidi(installata(), rel, leggi_stato().get("fallita")):
        if leggi_stato().get("fallita") == v:
            raise RuntimeError("la versione %s non si era installata: va chiesta col tasto" % v)
        return testo(installata())
    try:
        percorso = scarica(rel, scrivi)
        scrivi("Installo la versione %s (senza finestre, i dati restano)..." % v)
        codice = lancia_installer(percorso)
        if codice != 0:
            raise RuntimeError("l'installer e' uscito con il codice %s" % codice)
        if installata() != rel["versione"]:
            raise RuntimeError("dopo l'installer la versione installata e' %s, non %s"
                               % (testo(installata()), v))
    except Exception:
        scrivi_stato(fallita=v, quando_fallita=time.strftime("%Y-%m-%d %H:%M"))
        raise
    scrivi_stato(fallita=None, installata=v, quando=time.strftime("%Y-%m-%d %H:%M"))
    scrivi("Versione %s installata: vale dal prossimo avvio del programma." % v)
    return v


# --- riga di comando ----------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(description="Aggiornamenti dalle versioni pubblicate")
    ap.add_argument("azione", choices=("stato", "installa"))
    ap.add_argument("--breve", action="store_true",
                    help="una riga: installata|ultima|disponibile (per Masterflex.exe)")
    ap.add_argument("--anche-fallita", action="store_true")
    a = ap.parse_args(argv)
    r = _rete()
    cfg = r.carica() or r.senza_collegamento()
    if a.azione == "stato":
        try:
            c = controlla(cfg)
        except Exception as exc:                        # noqa: BLE001
            if a.breve:
                print("%s|?|errore: %s" % (testo(installata()) if installata() else "",
                                           r.spiega(exc)))
                return 1
            print("Controllo non riuscito: %s" % r.spiega(exc))
            return 1
        if a.breve:
            if c is None:
                print("%s||nessuna versione pubblicata" % (testo(installata()) if installata() else ""))
            else:
                print("%s|%s|%s" % (c["installata"], c["remota"]["breve"],
                                    "disponibile" if c["disponibile"] else
                                    ("fallita" if c["fallita"] == c["remota"]["breve"] else "aggiornato")))
            return 0
        print("Installata: %s" % (testo(installata()) if installata() else "senza numero (dal ramo main)"))
        if c is None:
            print("Nessuna versione pubblicata su %s: gli aggiornamenti vengono dal ramo %s."
                  % (cfg["repo_codice"], cfg["ramo"]))
        else:
            print("Ultima pubblicata: %s (%s)%s" % (c["remota"]["breve"], c["remota"]["tag"],
                                                    " - " + c["remota"]["messaggio"] if c["remota"]["messaggio"] else ""))
            print("AGGIORNAMENTO DISPONIBILE" if c["disponibile"] else
                  ("la %s non si era installata: 'installa --anche-fallita' per riprovare"
                   % c["fallita"] if c["fallita"] == c["remota"]["breve"] else "Gia' aggiornata."))
        return 0
    try:
        v = installa(cfg, anche_fallita=a.anche_fallita)
    except Exception as exc:                            # noqa: BLE001
        print("Aggiornamento non installato: %s" % r.spiega(exc))
        return 1
    print("Fatto: versione %s." % v)
    return 0


if __name__ == "__main__":
    sys.exit(main())
