# -*- coding: utf-8 -*-
"""
Orchestrazione: dal grezzo al file finale. La scansione del rullo sta in
service.py (ScanService.scansiona_rullo).

Ordine delle operazioni, che NON e' arbitrario:

  1. calibrazione (gia' applicata in acquisizione)
  2. fusione delle esposizioni multiple
  3. allineamento dei canali          <- prima di tutto il resto
  4. maschera difetti dal canale IR   <- sul negativo, dove i difetti sono netti
  5. inversione in spazio densita'
  6. bilanciamento e curve
  7. inpainting dei difetti           <- dopo l'inversione, sui valori finali
  8. raddrizzamento, ritaglio, export

Il punto 3 va per primo perche' tutto il resto presuppone canali sovrapposti.
Il 4 e il 7 sono separati apposta: la maschera si costruisce meglio prima
dell'inversione, la correzione si applica meglio dopo.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

import numpy as np

from . import bianconero, colore
from . import enhance as enh
from . import colonne, framing, invert, irclean, nitidezza, orient, registration
from .acquire import RawScan
from .config import mm_to_px


Progress = Optional[Callable[[str, float], None]]


def _tick(cb: Progress, msg: str, frac: float) -> None:
    if cb:
        cb(msg, max(0.0, min(1.0, frac)))


# --------------------------------------------------------------------------

@dataclass
class ProcessOptions:
    profile: invert.FilmProfile = field(default_factory=lambda: invert.PROFILES["c41"])
    auto_wb: float = 1.0
    auto_levels: bool = True
    saturation: float = 1.0
    curve: List = field(default_factory=list)

    # --- controlli dell'operatore (modulo colore) ---
    # Zero, uno o vuoto vuol dire "non toccare": il caso normale non costa
    # niente ne' in tempo ne' in qualita'.
    esposizione: float = 0.0            # in stop
    temperatura_k: float = 0.0          # 0 = bilanciamento in kelvin non usato
    tinta_vm: float = 0.0               # -1 verde ... +1 magenta
    wb_guadagni: Optional[List[float]] = None   # da campionamento neutro
    barra_r: float = 0.0                # barre tricromia, in scatti di densita'
    barra_g: float = 0.0
    barra_b: float = 0.0
    gamma_tono: float = 1.0
    contrasto: float = 0.0
    luminosita: float = 0.0
    chiarezza: float = 0.0
    hue: float = 0.0                    # gradi
    curva_r: List = field(default_factory=list)
    curva_g: List = field(default_factory=list)
    curva_b: List = field(default_factory=list)

    ir_strength: float = 1.0
    ir_threshold: float = 0.82
    # Digital ICE sui piani gia' allineati, prima della maschera semplice:
    # "aperto" e "filmscan" (ice_aperto.py), "openice" (ice_openice.py).
    # Vuoto: solo la pulizia semplice di irclean. Gira dove gira la
    # pipeline, quindi anche sugli elaboratori della rete.
    ice_motore: str = ""
    auto_crop: bool = True
    auto_straighten: bool = True
    crop_margin_px: int = 0
    subject_crop: bool = False          # ritaglio sul soggetto: proposta, non default
    subject_aspect: Optional[float] = None

    # --- miglioramento immagine ---
    grain_reduction: float = 0.0        # 0 = nessuna. Chroma-only per default
    grain_chroma_only: bool = True
    scratch_repair: float = 0.0         # rilevamento graffi SENZA infrarosso
    dust_repair: float = 0.0
    sharpen: float = 0.2                # di serie un filo di nitidezza (7/11/2026)
    grain_add: float = 0.0              # grana sintetica, resa estetica

    # --- orientamento ---
    auto_rotate: bool = False           # spento di default: e' un'euristica
    rotate_min_confidence: float = 0.45
    roll_mirror: Optional[orient.RollMirror] = None

    # --- LUT (look) ---
    # La sceglie il programma, non la singola richiesta: ScanService la mette
    # in ogni ProcessOptions (vedi ScanService.options). None = nessuna.
    lut: Optional[object] = None
    lut_intensita: float = 1.0

    # Tenere il negativo lineare a piena risoluzione nel risultato (per
    # l'export TIFF o DNG): costa ~35 MB, quindi solo quando serve.
    negativo_lineare: bool = False

    # --- dal rullo (rullo.py), riempiti dal servizio fotogramma per
    # fotogramma; None/"" = come prima, tutto dal singolo fotogramma ---
    base_rullo: Optional[tuple] = None          # trasmittanza della base
    correzione_densita: Optional[tuple] = None  # D da togliere per canale
    classe_esposizione: str = ""                # sottoesposto, sovraesposto...
    avvisi_rullo: List[str] = field(default_factory=list)

    # correzione di densita' locale (0 = spenta): schiarisce e scurisce per zone
    densita_locale: float = 0.0

    # False: niente colore automatico (equilibrio del rullo, bilanciamento,
    # livelli, ritocco delle classi d'esposizione). Resta solo l'inversione
    # sulla base della pellicola: il negativo com'e', da correggere a mano.
    colore_auto: bool = True

    # --- bianco e nero (bianconero.py): solo con un profilo monocromatico ---
    tono_bn: str = ""                   # "", alto, basso, esteso, duro
    viraggio: str = ""                  # "", seppia, selenio, caldo, freddo, cianotipia

    # --- dalla pellicola riconosciuta (pellicole_dx.py) ---
    # riduzione di grana di serie per la grana attesa; si usa solo se
    # l'operatore non ne ha scelta una (grain_reduction == 0)
    grana_pellicola: float = 0.0
    grana_pellicola_solo_croma: bool = True
    pellicola: str = ""                 # nome, per i metadati del file
    iso_pellicola: int = 0

    # --- la geometria gia' trovata (service: rullo_N_geometria.json) ---
    # Spostamenti dei canali, inclinazione, riquadro e orientamento del
    # fotogramma, salvati alla prima elaborazione (ProcessResult.geometria).
    # Con questi la riapertura non rifa' le stime, che sono la parte cara
    # (correlazione di fase, 41 rotazioni di prova, ricerca dei bordi); None
    # = si stima tutto. Dentro ci sono anche le scelte dell'operatore:
    #   "canali":   {"R": [dy, dx], "B": [dy, dx]} spostamento a mano in px,
    #               nelle coordinate del grezzo, sommato a quello automatico
    #   "rotazione": 0/90/180/270 a mano, prevale su quella automatica
    # Le stime si rifanno solo se si chiede (Riallinea) o se il grezzo e'
    # un altro (forma diversa: riscansione).
    geometria: Optional[Dict[str, object]] = None

    # --- colonne del sensore fuori posto (colonne.py), misurate sul rullo
    # dal servizio: {"forma", "colonne": {canale: [[i, guadagno|None, %]]},
    # "righe": {...}}. None = nessuna correzione.
    colonne_sensore: Optional[Dict[str, object]] = None


@dataclass
class ProcessResult:
    image: np.ndarray                    # (h, w, 3) float32 sRGB 0..1
    mask: Optional[np.ndarray] = None
    box: Optional[framing.FrameBox] = None
    shifts: Dict[str, tuple] = field(default_factory=dict)
    mask_coverage: float = 0.0
    warnings: List[str] = field(default_factory=list)
    orientation: Optional[orient.Orientation] = None

    # Il negativo com'e' uscito dal sensore, prima dell'inversione, ridotto a
    # dimensione da schermo. Serve al confronto prima/dopo nell'interfaccia:
    # senza, il "prima" sarebbe una ricostruzione, e mostrare una ricostruzione
    # spacciandola per il grezzo non aiuta a giudicare niente.
    # uint8 e gia' piccolo: qualche centinaio di KB, non un secondo originale.
    negativo: Optional[np.ndarray] = None

    # L'immagine lineare pronta per i controlli dell'operatore: e' la base da
    # cui si ricalcola l'anteprima a ogni movimento di un cursore, senza
    # rifare l'intera catena.
    base: Optional[np.ndarray] = None

    # Il negativo lineare a piena risoluzione (canali allineati, nessuna
    # inversione), solo se chiesto (opts.negativo_lineare): e' il file per
    # chi converte con altri programmi.
    lineare: Optional[np.ndarray] = None

    # secondi per passo dell'elaborazione (nome del passo -> s)
    tempi: Dict[str, float] = field(default_factory=dict)

    # la geometria usata, da salvare per la prossima volta (vedi
    # ProcessOptions.geometria): JSON puro
    geometria: Dict[str, object] = field(default_factory=dict)

    # la nitidezza del fotogramma (nitidezza.misura sul verde del grezzo):
    # serve al controllo del fuoco sul rullo, non cambia l'immagine
    nitidezza: Optional[Dict[str, object]] = None


def _abbassa_luci(img: np.ndarray, quanto: float = 0.3) -> np.ndarray:
    """Luci e alte luci un po' piu' basse (~10% a 3/4 della scala), il nero
    e il bianco pieno restano dove sono: come "Luci" in negativo in un
    programma di sviluppo. Sulla luminanza, i canali la seguono in
    proporzione. Curva y = x - quanto*4*(x-0,5)*(1-x) sopra il grigio medio:
    monotona finche' quanto <= 0,5 (Alessandro, 7/11/2026)."""
    lum = img.mean(axis=2, keepdims=True)
    x = np.clip(lum, 0.0, 1.0)
    y = np.where(x > 0.5, x - quanto * 4.0 * (x - 0.5) * (1.0 - x), x)
    return np.clip(img * (y / np.maximum(lum, 1e-6)), 0.0, 1.0).astype(np.float32)


# rosso, verde, blu: il caldo della stampa dopo il bilanciamento automatico.
# Fino al 10/11/2026 era [1,02, 1, 0,97]: il bianco automatico porta la scena
# a grigio e toglieva anche il caldo del sole (piazza al sole, rullo 8: il
# selciato a b -2,4, ciano). Scelto da Alessandro su cinque campioni
# affiancati: grigi a b +1,5 (un filo di caldo) e a +0,5 (un filo di
# magenta, contro la punta di verde), misurati sul selciato della piazza.
CALDO_STAMPA = np.array([1.070, 0.981, 0.8815], dtype=np.float32).reshape(1, 1, 3)


def _negativo_rgb(planes: Dict[str, np.ndarray]) -> Optional[np.ndarray]:
    """Il negativo come lo vede il sensore, in RGB, pronto per lo schermo.

    Niente inversione e nessuna correzione: si normalizza soltanto, perche' un
    negativo grezzo a video e' quasi nero e non si giudicherebbe nulla. La
    maschera arancione resta, ed e' giusto che resti: e' quello che la macchina
    ha davvero letto.
    """
    canali = [c for c in ("R", "G", "B") if c in planes]
    if not canali:
        return None
    if len(canali) == 1:                      # bianco e nero: un canale solo
        canali = canali * 3
    piani = []
    for c in canali:
        p = planes[c].astype(np.float32)
        lo, hi = np.percentile(invert.centro(p), (0.5, 99.5))
        piani.append(np.clip((p - lo) / max(hi - lo, 1e-6), 0, 1))
    return np.dstack(piani)


def _riduci_per_schermo(img: Optional[np.ndarray],
                        max_lato: int = 900) -> Optional[np.ndarray]:
    """Porta l'immagine a dimensione da schermo, per decimazione e non per media.

    La decimazione mostra la grana e i graffi com'e' giusto che si vedano a chi
    deve decidere se ripetere la scansione; una media li nasconderebbe.
    """
    if img is None:
        return None
    h, w = img.shape[:2]
    passo = max(1, int(max(h, w) / float(max_lato)))
    return (np.clip(img[::passo, ::passo], 0, 1) * 255).astype(np.uint8)


def _correzione(opts: ProcessOptions):
    """La correzione di densita' del rullo, dosata dal cursore del
    bilanciamento automatico (0 = niente)."""
    if opts.correzione_densita is None or opts.auto_wb <= 0 or not opts.colore_auto:
        return None
    return tuple(float(x) * float(opts.auto_wb) for x in opts.correzione_densita)


def _bilancia(img: np.ndarray, opts: ProcessOptions, rapida: bool = False) -> np.ndarray:
    """Bilanciamento, livelli, curva e ritocco della classe di esposizione.
    Con l'equilibrio del rullo il bilanciamento per fotogramma non si fa: il
    colore e' gia' stato messo a posto in densita', e rifarlo sul singolo
    fotogramma riporterebbe proprio l'errore che il rullo evita."""
    if not opts.colore_auto:
        if opts.curve:
            img = invert.apply_curve(img, opts.curve)
        return img
    if opts.correzione_densita is None and opts.auto_wb > 0:
        img = invert.auto_white_balance(img, opts.auto_wb)
    if opts.auto_wb > 0 and not opts.profile.monochrome:
        # un filo di caldo, come le stampe di laboratorio: col bianco
        # "esatto" restava un'aria blu (Alessandro, 7/11/2026)
        img = np.clip(img * CALDO_STAMPA, 0.0, 1.0).astype(np.float32)
    if opts.auto_levels:
        nero = 0.5 if opts.classe_esposizione == "velato" else 0.1
        bianco = 99.8
        if opts.tono_bn == "esteso" and opts.profile.monochrome:
            # la gamma estesa non taglia: quel che la curva salva deve esserci
            nero, bianco = 0.02, 99.97
        img = invert.auto_levels(img, black_pct=nero, white_pct=bianco)
        img = _abbassa_luci(img)
    if opts.curve:
        img = invert.apply_curve(img, opts.curve)
    if not opts.auto_levels:
        # luce automatica spenta nelle preferenze: niente ritocco di classe
        return img
    return _ritocco_classe(img, opts.classe_esposizione, rapida)


def _ritocco_classe(img: np.ndarray, classe: str, rapida: bool = False) -> np.ndarray:
    """Il ritocco di partenza per i negativi fuori esposizione, come i set
    "Film Scanner underexposed/overexposed" del programma originale.

    - sottoesposto (negativo chiaro): le ombre sono povere e rumorose; piu'
      contrasto nei toni bassi e meno rumore di colore;
    - sovraesposto (negativo denso): le alte luci si schiacciano; spalla
      morbida sopra il 72%.
    """
    if classe == "sottoesposto":
        img = np.clip(img, 0.0, 1.0) ** 1.12
        if not rapida:
            img, _ = enh.enhance(img, grain_reduction=0.35, chroma_only=True)
        return img.astype(np.float32)
    if classe == "sovraesposto":
        k = 0.72
        x = np.clip(img, 0.0, 1.0)
        spalla = k + (1.0 - k) * np.tanh((x - k) / (1.0 - k) * 1.3) / np.tanh(1.3)
        return np.where(x > k, spalla, x).astype(np.float32)
    return img


def _monocroma(img: np.ndarray) -> bool:
    """La base e' gia' in bianco e nero (canali uguali)? Un campione basta:
    l'inversione monocromatica li copia identici."""
    if img is None or img.ndim != 3 or img.shape[2] < 3:
        return False
    c = img[::37, ::37]
    return bool(np.array_equal(c[..., 0], c[..., 1]) and np.array_equal(c[..., 1], c[..., 2]))


# riduzione della sola grana colorata, di serie (enhance.reduce_grain)
RIDUZIONE_CROMA_SERIE = 0.35


def finiture(base: np.ndarray, opts: ProcessOptions):
    """Dalla base al fotogramma finito: i controlli dell'operatore e l'sRGB.

    Sta separata dal resto per una ragione pratica: e' l'unica parte che cambia
    quando si sposta un cursore, ed e' l'unica abbastanza leggera da poter
    essere rifatta a ogni movimento. Tutto cio' che la precede - allineamento,
    inversione, ritaglio - non dipende dai cursori e non ha senso ricalcolarlo.

    I controlli manuali vengono DOPO gli automatismi: l'automatico porta
    l'immagine a un punto di partenza ragionevole, la mano di chi guarda decide
    da li' in poi. Il contrario vanificherebbe il lavoro fatto.
    """
    if opts.densita_locale > 0:
        base = enh.densita_locale(base, opts.densita_locale)
    mono = bool(opts.profile.monochrome) or _monocroma(base)
    if mono and opts.tono_bn:
        base = bianconero.tono(base, opts.tono_bn)
    img = colore.applica(base, opts)

    if abs(opts.saturation - 1.0) > 1e-3:
        img = invert.saturation(img, opts.saturation)

    if opts.grain_reduction <= 0 and not mono:
        # Di serie la grana colorata si attenua: e' quella che una scansione
        # aggiunge rispetto alla pellicola (puntini rossi, verdi e blu sulla
        # pelle, riserva 7/11/2026), e va tolta PRIMA della nitidezza. La
        # grana di luminanza resta: e' il carattere della pellicola.
        forza = max(float(opts.grana_pellicola or 0.0), RIDUZIONE_CROMA_SERIE)
        img = enh.reduce_grain(img, forza, chroma_only=True)
    extra_mask = None
    if (opts.grain_reduction or opts.scratch_repair or opts.dust_repair
            or opts.sharpen or opts.grain_add):
        img, extra_mask = enh.enhance(
            img,
            grain_reduction=opts.grain_reduction,
            chroma_only=opts.grain_chroma_only,
            scratch_repair=opts.scratch_repair,
            dust_repair=opts.dust_repair,
            sharpen=opts.sharpen,
            grain_add=opts.grain_add)
    if (opts.grain_reduction <= 0 and opts.grana_pellicola > 0
            and not (opts.grana_pellicola_solo_croma and not mono)):
        # la grana che ci si aspetta da questa pellicola, anche di
        # luminanza (B/N), solo se l'operatore non ha scelto lui; quella
        # solo sul colore e' gia' fatta sopra
        img = enh.reduce_grain(img, opts.grana_pellicola, chroma_only=False)

    if mono and opts.viraggio:
        img = bianconero.viraggio(img, opts.viraggio)
    img = invert.to_srgb(img)
    # La LUT per ultima, sull'sRGB finito: e' li' che un look .cube si
    # aspetta di lavorare, e resta fuori dal grezzo e dalla base.
    if opts.lut is not None and opts.lut_intensita > 0:
        from . import lut as _lut
        img = _lut.applica(img, opts.lut, opts.lut_intensita)
    return img, extra_mask


def _digital_ice(planes: Dict[str, np.ndarray], motore: str, dpi: int) -> Dict[str, np.ndarray]:
    """R, G, B puliti dal motore scelto, senza IR."""
    from .irclean import ir_senza_immagine
    if ir_senza_immagine(planes["IR"]):
        raise RuntimeError("canale IR saturo, senza immagine")
    piani = [planes[c] for c in ("R", "G", "B", "IR")]
    if motore == "openice":
        from . import ice_openice
        (r, g, b), _ = ice_openice.pulisci_piani(*piani, dpi=dpi)
    elif motore in ("aperto", "filmscan"):
        from . import ice_aperto
        (r, g, b), esito = ice_aperto.pulisci_piani(*piani, dpi=dpi,
                                                     migliorie=(motore == "filmscan"))
        if float(esito.get("cambiati_pct") or 0) > 15.0:
            raise RuntimeError("ha cambiato il %.0f%% dell'immagine" % esito["cambiati_pct"])
    else:
        raise RuntimeError("motore sconosciuto: %s" % motore)
    nuovi = dict(planes)
    nuovi.update(R=r, G=g, B=b)
    del nuovi["IR"]
    return nuovi


def process(raw: RawScan, opts: ProcessOptions,
            progress: Progress = None) -> ProcessResult:
    warnings: List[str] = []
    # quanto costa ogni passo: va nel registro (service._esporta). Sulla
    # riserva un fotogramma costava ~23 s (7/11/2026) e bisogna sapere dove.
    import time as _time
    tempi: Dict[str, float] = {}
    corrente = ["inizio", _time.time()]

    def _t(msg: str, frac: float) -> None:
        adesso = _time.time()
        tempi[corrente[0]] = round(tempi.get(corrente[0], 0.0) + adesso - corrente[1], 2)
        corrente[0], corrente[1] = msg, adesso
        _tick(progress, msg, frac)

    # --- 2. fusione esposizioni ---
    _t("Fusione esposizioni", 0.05)
    planes: Dict[str, np.ndarray] = {}
    exposures = raw.meta.exposures or [1.0]
    for ch, stack in raw.planes.items():
        planes[ch] = registration.merge_exposures(stack, exposures[:len(stack)]) \
            if len(stack) > 1 else stack[0]

    # --- 2b. colonne del sensore fuori posto (colonne.py) ---
    # Prima dell'allineamento, che sposta i canali di frazioni di pixel e
    # allargherebbe la riga, e prima del Digital ICE, che nell'IR la
    # scambierebbe per un graffio lungo tutto il fotogramma.
    if opts.colonne_sensore:
        try:
            planes, _ = colonne.applica(planes, opts.colonne_sensore)
        except Exception as exc:                        # noqa: BLE001
            warnings.append("Colonne del sensore non corrette (%s)." % exc)

    # --- controllo del fuoco: la nitidezza del verde, prima che
    # l'allineamento la ammorbidisca. Solo una misura. ---
    misura_fuoco = None
    piano_fuoco = planes.get("G")
    if piano_fuoco is None:
        piano_fuoco = next((p for c, p in planes.items() if c != "IR"), None)
    if piano_fuoco is not None:
        try:
            misura_fuoco = nitidezza.misura(piano_fuoco, raw.meta.dpi or None)
        except Exception:                               # noqa: BLE001
            misura_fuoco = None

    # --- la geometria salvata, se e' di questo grezzo ---
    forma = [int(v) for v in next(iter(planes.values())).shape[:2]]
    geo_in = dict(opts.geometria or {})
    if geo_in.get("forma") and list(geo_in["forma"]) != forma:
        geo_in = {}                 # un altro grezzo: non vale niente
    geo: Dict[str, object] = {"forma": forma}
    a_mano = dict((c, (float(v[0]), float(v[1])))
                  for c, v in (geo_in.get("canali") or {}).items()
                  if c in planes and (v[0] or v[1]))

    # --- 3. allineamento canali ---
    _t("Allineamento canali", 0.15)
    salvati = geo_in.get("spostamenti") or {}
    if salvati and all(c in salvati for c in planes):
        shifts = dict((c, (float(salvati[c][0]), float(salvati[c][1]))) for c in planes)
        planes, _ = registration.apply_shifts(planes, shifts, a_mano)
    else:
        planes, shifts = registration.register_channels(planes, reference="G")
        if a_mano:
            planes, _ = registration.apply_shifts(planes, {}, a_mano)
    geo["spostamenti"] = dict((c, [round(float(v[0]), 3), round(float(v[1]), 3)])
                              for c, v in shifts.items())
    if a_mano:
        geo["canali"] = dict((c, [v[0], v[1]]) for c, v in a_mano.items())
    big = [c for c, (dy, dx) in shifts.items() if abs(dy) > 2 or abs(dx) > 2]
    if big:
        warnings.append(
            "Disallineamento oltre 2 px sui canali %s: probabile gioco meccanico "
            "nel trascinamento, da verificare sulla macchina." % ", ".join(big))

    # --- 3b. Digital ICE (ice_aperto / ice_openice) ---
    # Dopo l'allineamento: i canali si leggono uno per volta e possono
    # essere spostati di un pixel, e il Digital ICE ricostruisce R, G e B con
    # la stessa maschera. Riuscito, l'IR non serve piu' e la pulizia
    # semplice (passi 4 e 7) non si fa; non riuscito, resta lei.
    if (opts.ice_motore and opts.ir_strength > 0 and "IR" in planes
            and all(c in planes for c in ("R", "G", "B"))):
        _t("Digital ICE", 0.25)
        try:
            planes = _digital_ice(planes, opts.ice_motore, int(raw.meta.dpi or 1569))
        except Exception as exc:                        # noqa: BLE001
            warnings.append("Digital ICE %s non applicato (%s): pulizia semplice."
                            % (opts.ice_motore, exc))

    ir = planes.get("IR")

    # --- 4. maschera difetti ---
    _t("Rilevamento difetti (IR)", 0.30)
    mask = None
    if ir is not None and opts.ir_strength > 0 and irclean.ir_senza_immagine(ir):
        # IR saturo o costante (riserva, 7/11/2026): la maschera segnerebbe
        # colonne a caso. Niente correzione, e lo si dice.
        warnings.append(
            "Digital ICE non applicato: il canale infrarosso e' saturo (senza "
            "immagine), la pulizia da polvere e graffi non si puo' fare su "
            "questo fotogramma.")
        cov = 0.0
    elif ir is not None and opts.ir_strength > 0:
        mask = irclean.defect_mask(ir, threshold=opts.ir_threshold)
        cov = irclean.mask_coverage(mask)
        if cov > 8.0:
            warnings.append(
                "La maschera IR copre il %.1f%% del fotogramma. Se la pellicola e' "
                "bianco e nero a base argento l'IR non va usato: e' opaca "
                "all'infrarosso e la maschera non significa nulla." % cov)
    else:
        cov = 0.0

    # --- 5. inversione ---
    _t("Inversione negativo", 0.45)
    # Il negativo segue la stessa strada geometrica del positivo: se il
    # confronto prima/dopo mostrasse due inquadrature diverse ingannerebbe
    # invece di aiutare, ed e' esattamente cio' che serve NON fare.
    negativo = _negativo_rgb(planes)
    warnings.extend(opts.avvisi_rullo or [])
    lineare = None
    if opts.negativo_lineare:
        canali = [c for c in ("R", "G", "B") if c in planes] or [riferimento_lin(planes)]
        if len(canali) == 1:
            canali = canali * 3
        lineare = np.stack([np.clip(planes[c], 0.0, 1.0) for c in canali],
                           axis=-1).astype(np.float32)
        if opts.roll_mirror is not None and opts.roll_mirror.flip_h:
            lineare = lineare[:, ::-1]
    img = invert.invert_negative(planes, opts.profile, dmin=opts.base_rullo,
                                 correzione_densita=_correzione(opts))

    # --- 6. colore ---
    _t("Bilanciamento colore", 0.60)
    img = _bilancia(img, opts)

    # --- 7. inpainting ---
    if mask is not None and mask.any() and opts.ir_strength > 0:
        _t("Correzione difetti", 0.72)
        img = irclean.inpaint(img, mask, strength=opts.ir_strength)

    # --- 8. geometria ---
    box = None
    riferimento = "G" if "G" in planes else next(
        (c for c in planes if c != "IR"), None)
    density = -np.log10(np.clip(planes[riferimento], 1e-5, None))

    r_salvato = geo_in.get("riquadro")
    riquadro_salvato = bool(
        opts.auto_crop and r_salvato
        and int(geo_in.get("margine", -1)) == int(opts.crop_margin_px)
        and bool(geo_in.get("raddrizzato")) == bool(opts.auto_straighten))
    # l'angolo scelto a mano (Geometria) vale anche con il raddrizzamento
    # automatico spento nelle preferenze
    if opts.auto_straighten or geo_in.get("angolo_mano"):
        _t("Raddrizzamento", 0.82)
        if "angolo" in geo_in:
            angle = float(geo_in["angolo"])
        else:
            angle = framing.estimate_skew(density)
        geo["angolo"] = round(float(angle), 3)
        if geo_in.get("angolo_mano"):
            geo["angolo_mano"] = True
        if abs(angle) > 0.02:
            img = framing.straighten(img, angle)
            # la densita' serve solo a cercare i bordi: con il riquadro
            # salvato non si gira; negativo (per lo schermo) e maschera
            # bastano bilineari
            if not riquadro_salvato:
                density = framing.straighten(density, angle, order=1)
            if negativo is not None:
                negativo = framing.straighten(negativo, angle, order=1)
            if mask is not None:
                mask = framing.straighten(mask.astype(np.float32), angle, order=1) > 0.5

    # Il ritaglio. Tre casi:
    # - il riquadro scelto a mano dall'operatore (geometria "riquadro_mano",
    #   coordinate dell'immagine raddrizzata, prima dell'orientamento): vale
    #   sempre, anche con il ritaglio automatico spento;
    # - "senza_ritaglio": il fotogramma intero, per disegnare quel riquadro;
    # - il ritaglio automatico, ma solo se i bordi si sono trovati con
    #   certezza. Altrimenti il file resta intero: il ritaglio nominale del
    #   formato poteva tagliare via un pezzo di fotogramma, che non si
    #   recupera; ritagliare a mano dopo si puo' sempre (Alessandro, 7/11/2026).
    mano = geo_in.get("riquadro_mano")
    if mano and not geo_in.get("senza_ritaglio"):
        _t("Ritaglio fotogramma", 0.88)
        h_im, w_im = img.shape[:2]
        y0, x0, y1, x1 = [int(v) for v in mano[:4]]
        y0, y1 = max(0, min(y0, h_im - 2)), max(1, min(y1, h_im))
        x0, x1 = max(0, min(x0, w_im - 2)), max(1, min(x1, w_im))
        if y1 > y0 + 1 and x1 > x0 + 1:
            box = framing.FrameBox(y0, x0, y1, x1, confidence=1.0)
            geo["riquadro_mano"] = [y0, x0, y1, x1]
    elif opts.auto_crop and not geo_in.get("senza_ritaglio"):
        _t("Ritaglio fotogramma", 0.88)
        ew = mm_to_px(36.0, raw.meta.dpi)
        eh = mm_to_px(24.0, raw.meta.dpi)
        r = r_salvato
        if riquadro_salvato:
            box = framing.FrameBox(int(r[0]), int(r[1]), int(r[2]), int(r[3]),
                                   confidence=float(r[4]))
        else:
            box = framing.detect_frame(density, ir, ew, eh, opts.crop_margin_px)
        geo["riquadro"] = [int(box.y0), int(box.x0), int(box.y1), int(box.x1),
                           round(float(box.confidence), 3)]
        geo["margine"] = int(opts.crop_margin_px)
        geo["raddrizzato"] = bool(opts.auto_straighten)
        if box.confidence < 0.5:
            warnings.append(
                "Bordi del fotogramma non individuati con certezza: lasciato intero, "
                "da ritagliare a mano (Ruota e canali, Ritaglia) o dopo.")
            box = None
    if mano and geo_in.get("senza_ritaglio"):
        geo["riquadro_mano"] = [int(v) for v in mano[:4]]
    if box is not None:
        img = framing.crop(img, box)
        if negativo is not None:
            negativo = framing.crop(negativo, box)
        if mask is not None:
            mask = framing.crop(mask, box)

    if opts.subject_crop:
        _t("Centratura sul soggetto", 0.92)
        sbox = framing.suggest_crop(img, opts.subject_aspect)
        img = framing.crop(img, sbox)
        if negativo is not None:
            negativo = framing.crop(negativo, sbox)
        if mask is not None:
            mask = framing.crop(mask, sbox)

    # --- 9. orientamento ---
    orientation = None
    specchio = bool(opts.roll_mirror is not None and opts.roll_mirror.confirmed
                    and opts.roll_mirror.flip_h)
    a_mano_rot = geo_in.get("rotazione")
    salvata_rot = geo_in.get("orientamento") if opts.auto_rotate else None
    if a_mano_rot is not None or salvata_rot is not None:
        # scelta a mano, o rotazione automatica gia' trovata: niente stima
        _t("Orientamento", 0.93)
        rot = int(a_mano_rot if a_mano_rot is not None else salvata_rot) % 360
        orientation = orient.Orientation(rot, specchio, False, 1.0,
                                         "a mano" if a_mano_rot is not None else "salvato")
        if not orientation.is_identity:
            img = orient.apply_orientation(img, orientation)
            if negativo is not None:
                negativo = orient.apply_orientation(negativo, orientation)
            if mask is not None:
                mask = orient.apply_orientation(mask.astype(np.float32), orientation) > 0.5
    elif opts.auto_rotate or opts.roll_mirror is not None:
        _t("Orientamento", 0.93)
        img, orientation = orient.auto_orient(
            img, roll_mirror=opts.roll_mirror, rotate=opts.auto_rotate,
            min_confidence=opts.rotate_min_confidence)
        if orientation is not None and not orientation.is_identity:
            if negativo is not None:
                negativo = orient.apply_orientation(negativo, orientation)
            if mask is not None:
                mask = orient.apply_orientation(
                    mask.astype(np.float32), orientation) > 0.5
        if (opts.auto_rotate and orientation is not None
                and orientation.rotation == 0 and orientation.confidence < opts.rotate_min_confidence):
            warnings.append(
                "Orientamento non determinato con sicurezza (%s): il fotogramma "
                "e' stato lasciato com'e'." % orientation.reason)

    # --- 10. la base, e da qui in poi solo la mano dell'operatore ---
    #
    # Tutto quello che viene prima non dipende dai cursori: allineamento,
    # maschera IR, inversione, ritaglio, orientamento. E' anche la parte che
    # costa - decine di secondi su un PC del 2009. Tenerla da parte significa
    # che spostare "contrasto" non la rifa' da capo.
    #
    # Da qui in giu' c'e' solo roba per-pixel, che su una copia ridotta si
    # calcola in un battito di ciglia. E' il motivo per cui i cursori adesso
    # rispondono subito.
    base = img
    img, extra_mask = finiture(base, opts)
    if extra_mask is not None:
        mask = extra_mask if mask is None else (mask | extra_mask)

    if a_mano_rot is not None:
        geo["rotazione"] = int(a_mano_rot) % 360
    if opts.auto_rotate and orientation is not None:
        geo["orientamento"] = int(orientation.rotation)
    geo["specchio"] = bool(orientation.flip_h) if orientation is not None else False

    _t("Fatto", 1.0)
    tempi.pop("inizio", None)
    return ProcessResult(img, mask, box, shifts, cov, warnings, orientation,
                         _riduci_per_schermo(negativo), base, lineare, tempi,
                         geometria=geo, nitidezza=misura_fuoco)


def riferimento_lin(planes: Dict[str, np.ndarray]) -> str:
    """Il canale visibile di un grezzo a un canale solo (bianco e nero)."""
    return next(c for c in planes if c != "IR")


def anteprima_rapida(raw: RawScan, opts: ProcessOptions, lato: int = 700):
    """L'anteprima che si vede subito durante il rullo, mentre l'elaborazione
    completa lavora in sottofondo: (immagine, negativo per lo schermo, base).

    Stessa inversione e stesso colore dell'elaborazione vera, ma su una copia
    decimata a circa 'lato' pixel e senza i passi che costano: allineamento
    dei canali (a questa scala lo scarto e' sotto il pixel), IR, ritaglio,
    raddrizzamento, orientamento. La specchiatura del rullo si', perche' e'
    gratis e un'anteprima specchiata confonde. Non si salva: il file vero lo
    fa process().
    """
    exposures = raw.meta.exposures or [1.0]
    piani = dict((c, s) for c, s in raw.planes.items() if c != "IR")
    if not piani:
        raise ValueError("nessun canale visibile nel grezzo")
    h, w = next(iter(piani.values()))[0].shape[:2]
    passo = max(1, int(max(h, w) / float(lato)))
    piccoli: Dict[str, np.ndarray] = {}
    for ch, stack in piani.items():
        ridotti = [np.ascontiguousarray(s[::passo, ::passo]) for s in stack]
        piccoli[ch] = (registration.merge_exposures(ridotti, exposures[:len(ridotti)])
                       if len(ridotti) > 1 else ridotti[0])

    negativo = _negativo_rgb(piccoli)
    img = invert.invert_negative(piccoli, opts.profile, dmin=opts.base_rullo,
                                 correzione_densita=_correzione(opts))
    img = _bilancia(img, opts, rapida=True)
    if opts.roll_mirror is not None and opts.roll_mirror.flip_h:
        img = img[:, ::-1]
        if negativo is not None:
            negativo = negativo[:, ::-1]
    base = np.ascontiguousarray(img)
    finita, _ = finiture(base, opts)
    return finita, _riduci_per_schermo(negativo), base


# --------------------------------------------------------------------------
# Export
# --------------------------------------------------------------------------

MARCA = "Gretag"
MODELLO = "Masterflex D1008"
PROGRAMMA = "filmscan"


def _ascii(testo: str) -> str:
    """I campi EXIF/TIFF sono ASCII: le lettere accentate si semplificano
    invece di diventare punti interrogativi in Esplora risorse."""
    import unicodedata
    t = unicodedata.normalize("NFKD", str(testo or ""))
    return t.encode("ascii", "ignore").decode("ascii")


def _data_exif(meta: Optional[Dict[str, object]]) -> str:
    import time as _t
    quando = (meta or {}).get("data") or _t.time()
    return _t.strftime("%Y:%m:%d %H:%M:%S", _t.localtime(float(quando)))


def _xmp(meta: Dict[str, object]) -> bytes:
    """Pacchetto XMP con pellicola e ISO: e' dove Lightroom, Bridge e
    exiftool cercano le parole chiave e la sensibilita' di un TIFF."""
    from xml.sax.saxutils import escape
    parole = [str(p) for p in (meta.get("parole") or []) if p]
    iso = int(meta.get("iso") or 0)
    righe = ['<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?>',
             '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF '
             'xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">',
             '<rdf:Description rdf:about="" '
             'xmlns:dc="http://purl.org/dc/elements/1.1/" '
             'xmlns:exif="http://ns.adobe.com/exif/1.0/">']
    if meta.get("descrizione"):
        righe.append('<dc:description><rdf:Alt><rdf:li xml:lang="x-default">%s'
                     '</rdf:li></rdf:Alt></dc:description>'
                     % escape(str(meta["descrizione"])))
    if parole:
        righe.append("<dc:subject><rdf:Bag>%s</rdf:Bag></dc:subject>" % "".join(
            "<rdf:li>%s</rdf:li>" % escape(p) for p in parole))
    if iso:
        righe.append("<exif:ISOSpeedRatings><rdf:Seq><rdf:li>%d</rdf:li>"
                     "</rdf:Seq></exif:ISOSpeedRatings>" % iso)
    righe.append('</rdf:Description></rdf:RDF></x:xmpmeta><?xpacket end="w"?>')
    return "".join(righe).encode("utf-8")


def _xp(testo: str) -> bytes:
    """I campi XP* di Windows (Tag, Commenti in Esplora risorse): UTF-16."""
    return (str(testo) + "\0").encode("utf-16-le")


def export(img: np.ndarray, path: str, fmt: str = "tiff16",
           jpeg_quality: int = 95,
           meta: Optional[Dict[str, object]] = None) -> str:
    """Scrive il file finale. Il TIFF a 16 bit e' il default consigliato:
    conserva la gamma tonale per eventuali ritocchi successivi.

    'meta' finisce dentro il file (TIFF e JPEG; il PNG a 16 bit no, non c'e'
    chi lo sappia scrivere fra le librerie che abbiamo): descrizione
    (ordine, rullo, fotogramma, numero di bordo, pellicola), data di
    scansione, dpi veri, scanner e programma. Cosi' un file preso
    dall'archivio dice da solo cos'e', anche fuori da filmscan. Il nome del
    cliente no: i file vanno al cliente e magari oltre.

    La pellicola riconosciuta dal DX ("pellicola", "iso") va nella
    descrizione, nella sensibilita' EXIF (ISOSpeedRatings: i programmi la
    mostrano come l'ISO della "fotocamera"), nelle parole chiave di Windows
    (XPKeywords) e, nei TIFF, nell'XMP."""
    from PIL import Image

    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    arr = np.clip(img, 0.0, 1.0)
    meta = meta or {}
    descrizione = _ascii(meta.get("descrizione", ""))
    dpi = float(meta.get("dpi") or 0) or None
    data = _data_exif(meta)
    iso = int(meta.get("iso") or 0)
    parole = [str(p) for p in (meta.get("parole") or []) if p]
    xmp = _xmp(meta) if (parole or iso) else b""
    xp = _xp("; ".join(parole)) if parole else b""

    if fmt == "tiff16":
        # PIL non sa scrivere TIFF RGB a 16 bit: serve tifffile (o imageio).
        data16 = (arr * 65535).astype(np.uint16)
        try:
            import tifffile
            tifffile.imwrite(
                path, data16, photometric="rgb", metadata=None,
                description=descrizione or None, software=PROGRAMMA,
                datetime=data,
                resolution=(dpi, dpi) if dpi else None,
                resolutionunit="INCH" if dpi else None,
                extratags=[(271, "s", 0, MARCA, True),
                           (272, "s", 0, MODELLO, True)]
                + ([(700, "B", len(xmp), xmp, True)] if xmp else [])
                + ([(40094, "B", len(xp), xp, True)] if xp else []))
        except ImportError:
            import imageio.v3 as iio
            iio.imwrite(path, data16)
    elif fmt == "tiff8":
        info = {270: descrizione, 271: MARCA, 272: MODELLO, 305: PROGRAMMA,
                306: data}
        if xmp:
            info[700] = xmp
        Image.fromarray((arr * 255).astype(np.uint8), "RGB").save(
            path, format="TIFF", tiffinfo=info,
            **({"dpi": (dpi, dpi)} if dpi else {}))
    elif fmt == "png":
        import imageio.v3 as iio
        iio.imwrite(path, (arr * 65535).astype(np.uint16))
    else:
        pil = Image.fromarray((arr * 255).astype(np.uint8), "RGB")
        exif = Image.Exif()
        for tag, valore in ((270, descrizione), (271, MARCA), (272, MODELLO),
                            (305, PROGRAMMA), (306, data)):
            if valore:
                exif[tag] = valore
        if xp:
            exif[0x9C9E] = xp                     # XPKeywords
        if iso:
            exif.get_ifd(0x8769)[0x8827] = iso    # ISOSpeedRatings
        pil.save(path, format="JPEG", quality=jpeg_quality, subsampling=0,
                 exif=exif.tobytes(), **({"dpi": (dpi, dpi)} if dpi else {}))
    return path


# Il negativo lineare per altri programmi (Negative Lab Pro, darktable,
# Lightroom): i tre canali allineati e calibrati, senza inversione ne'
# correzioni, a 16 bit. In TIFF lo legge tutto; in DNG (LinearRaw, come i
# DNG di VueScan) Lightroom lo tratta da RAW, che e' quello che Negative
# Lab Pro vuole.
#
# La matrice colore del DNG (ColorMatrix1, XYZ -> camera) e' quella
# dell'sRGB lineare: i LED della testa non sono primari sRGB, ma per un
# negativo da invertire serve un riferimento stabile e dichiarato, non
# una colorimetria della pellicola, che nessuno dei due ha.
_XYZ_A_SRGB = (3.2406, -1.5372, -0.4986,
               -0.9689, 1.8758, 0.0415,
               0.0557, -0.2040, 1.0570)


def export_negativo(lineare: np.ndarray, path: str, fmt: str = "dng",
                    meta: Optional[Dict[str, object]] = None) -> str:
    """Scrive il negativo lineare: fmt "tiff" (RGB 16 bit) o "dng"."""
    import tifffile

    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    meta = meta or {}
    dati = (np.clip(lineare, 0.0, 1.0) * 65535.0 + 0.5).astype(np.uint16)
    descrizione = _ascii(meta.get("descrizione", "")) or None
    dpi = float(meta.get("dpi") or 0) or None
    comuni = dict(metadata=None, description=descrizione, software=PROGRAMMA,
                  datetime=_data_exif(meta),
                  resolution=(dpi, dpi) if dpi else None,
                  resolutionunit="INCH" if dpi else None)
    marca = [(271, "s", 0, MARCA, True), (272, "s", 0, MODELLO, True)]
    if meta.get("parole") or meta.get("iso"):
        xmp = _xmp(meta)
        marca.append((700, "B", len(xmp), xmp, True))
    if fmt == "tiff":
        tifffile.imwrite(path, dati, photometric="rgb", extratags=marca, **comuni)
        return path

    def razionali(valori, den=10000):
        fuori = []
        for v in valori:
            fuori += [int(round(v * den)), den]
        return tuple(fuori)

    tag_dng = marca + [
        (50706, "B", 4, (1, 4, 0, 0), True),                 # DNGVersion
        (50707, "B", 4, (1, 1, 0, 0), True),                 # DNGBackwardVersion
        (50708, "s", 0, "%s %s" % (MARCA, MODELLO), True),   # UniqueCameraModel
        (50714, "I", 3, (0, 0, 0), True),                    # BlackLevel
        (50717, "I", 3, (65535, 65535, 65535), True),        # WhiteLevel
        (50721, "2i", 9, razionali(_XYZ_A_SRGB), True),      # ColorMatrix1
        (50728, "2I", 3, (1, 1, 1, 1, 1, 1), True),          # AsShotNeutral
        (50778, "H", 1, 21, True),                           # CalibrationIlluminant1 = D65
    ]
    tifffile.imwrite(path, dati, photometric=34892, planarconfig="contig",
                     subfiletype=0, extratags=tag_dng, **comuni)
    return path


def export_mask(mask: np.ndarray, path: str) -> str:
    """Esporta la maschera difetti come file separato.

    Serve quando l'inpainting automatico sbaglia - tipicamente sui volti - e si
    vuole rifare la correzione a mano in un editor esterno.
    """
    from PIL import Image
    Image.fromarray((mask.astype(np.uint8) * 255), mode="L").save(path)
    return path
