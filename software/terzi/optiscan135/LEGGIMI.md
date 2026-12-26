# optiscan135 (terze parti)

Due moduli di filmscan riprendono idee e numeri di
[optiscan135](https://github.com/sasha-nordiclab/optiscan135), il driver
aperto per lo scanner Plustek OpticFilm 135 (licenza MIT, testo in
`LICENSE-MIT`; letto il 26/12/2026, commit `f534f7f`):

- `filmscan/colonne.py`: le colonne del sensore fuori posto, dall'idea di
  `optiscan/picture/stripes.py` (un difetto del sensore c'è in tutto il
  passaggio, l'immagine no). Loro hanno un sensore lineare e confrontano
  blocchi di righe; da noi il sensore è un'area e i blocchi sono i
  fotogrammi del rullo. Le regole per scartare bordi e graffi sono nostre.
- `filmscan/nitidezza.py`: la misura della nitidezza dallo spettro del
  fotogramma, da `optiscan/picture/sharpness.py`, con gli stessi numeri.
  Il confronto con i compagni del rullo (FuocoRullo) è nostro.

Le funzioni di base (media dei vicini, spettro, taglio) seguono da vicino
le loro, riscritte per numpy 1.22 e Python 3.8 e con i nomi in italiano:
per questo la licenza MIT e il nome dell'autore stanno qui e nei moduli.
