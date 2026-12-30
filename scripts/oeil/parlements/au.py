"""Australie : interventions à la Chambre des représentants du Parlement fédéral (Hansard).

Le site officiel du Hansard (ParlInfo, parlinfo.aph.gov.au) répond « HTTP 403 - Azure WAF JS Challenge » aux
requêtes automatiques (testé le 16/11/2026) : on ne le contourne pas. Deux sources ouvertes le remplacent :

1. Jeu de données universitaire (Lindsay Katz et Rohan Alexander, Université de Toronto), licence CC BY 4.0,
   DOI 10.5281/zenodo.17351233 : tout le Hansard de la Chambre des représentants du 2 mars 1998 au 31 juillet 2025,
   extrait des fichiers XML officiels, une ligne par prise de parole. Un fichier de 580 Mo, téléchargé une fois
   dans `input/parlements/au/`.
2. Complément pour les séances postérieures au 31 juillet 2025 : les fichiers XML par jour de séance republiés par
   l'association OpenAustralia (data.openaustralia.org.au, téléchargement libre, sans l'API qui exige une clé).
   Ce n'est pas une source officielle mais une reprise du Hansard officiel ; `chercher(..., complement=False)`
   s'en passe. Les deux sources ne découpent pas tout à fait pareil : voir « limites ».

Le Sénat n'est pas couvert (le jeu universitaire ne le contient pas).

    python scripts/oeil/parlements/au.py "Global South" 2012 2026
"""
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import date

try:
    from . import _eurasie as c
    from . import _extraits as x
except ImportError:  # exécution directe du fichier
    import _eurasie as c
    import _extraits as x

NOM = "Australie"
CHAMBRE = "Chambre des représentants (Parlement fédéral)"
LANGUE = "en"
SOURCE = "https://doi.org/10.5281/zenodo.17351233"

FICHIER = "corpus_1998_to_2025.parquet"
ZENODO = f"https://zenodo.org/api/records/17351233/files/{FICHIER}/content"
MD5 = "44ddfed59b3363ef3661f360bca5ac35"
OA = "https://data.openaustralia.org.au/scrapedxml/representatives_debates/"
PAUSE = 1.0
HORS_PAROLE = ["Business start", "Stage direction"]   # lignes du jeu universitaire qui ne sont pas des paroles


def _lien(jour: str) -> str:
    """Lien officiel vers le Hansard de la Chambre pour ce jour (ParlInfo ; il s'ouvre dans un navigateur, pas par script)."""
    a, m, j = (int(x) for x in jour.split("-"))
    return ("https://parlinfo.aph.gov.au/parlInfo/search/display/display.w3p;adv=yes;orderBy=_fragment_number,doc_date-rev;"
            f"page=0;query=Dataset%3Ahansardr,hansardr80%20Date%3A{j}%2F{m}%2F{a};rec=0;resCount=Default")


def _corpus():
    """Chemin du fichier universitaire ; le télécharge depuis Zenodo s'il manque (580 Mo, empreinte vérifiée)."""
    import hashlib
    chemin = c.dossier("au") / FICHIER
    if chemin.exists():
        return chemin
    c.suivi(f"au : téléchargement de {FICHIER} (580 Mo) depuis Zenodo")
    tmp, h = chemin.with_name(FICHIER + ".part"), hashlib.md5()
    with c._session.get(ZENODO, stream=True, timeout=600) as r:
        r.raise_for_status()
        with open(tmp, "wb") as f:
            for bloc in r.iter_content(1 << 20):
                f.write(bloc)
                h.update(bloc)
    if h.hexdigest() != MD5:
        tmp.unlink()
        raise RuntimeError("au : empreinte MD5 inattendue pour le fichier Zenodo (nouvelle version du jeu ?)")
    tmp.replace(chemin)
    return chemin


def _lignes(debut: int, fin: int):
    """Lignes « paroles » du jeu universitaire sur la période (LazyFrame polars), questions écrites à part."""
    import polars as pl
    return (pl.scan_parquet(_corpus())
            .filter(pl.col("date").is_between(date(debut, 1, 1), date(fin, 12, 31)))
            .filter(pl.col("body").is_not_null() & ~pl.col("name").fill_null("").is_in(HORS_PAROLE)
                    & (pl.col("div_flag").cast(pl.Utf8).fill_null("0") != "1"))
            .with_columns(ecrit=pl.col("q_in_writing").cast(pl.Utf8).fill_null("0") == "1"))


def _fin_corpus() -> str:
    import polars as pl
    return str(pl.scan_parquet(_corpus()).select(pl.col("date").max()).collect().item())


def _motif_rust(expression: str) -> str:
    """Le même motif que `c.motif`, écrit pour le moteur d'expressions de polars (pas de regard en arrière)."""
    return (r"(?i)(?:^|\W)" + r"[\s‐‑‒–—―\-]+".join(re.sub(r"['’ʼ‘]", "['’ʼ‘]", re.escape(m)) for m in c.mots(expression))
            + r"(?:\W|$)")


def _jours_complement(apres: str, debut: int, fin: int) -> list[str]:
    h = c.obtenir("au", OA, pause=PAUSE, jours=1)
    jours = sorted(set(re.findall(r'href="(\d{4}-\d{2}-\d{2})\.xml"', h)))
    if not jours:
        raise RuntimeError("au : liste des séances introuvable sur " + OA)
    return [j for j in jours if j > apres and debut <= int(j[:4]) <= fin]


def _prises_complement(jour: str) -> list[dict]:
    recent = (date.today() - date.fromisoformat(jour)).days < 45   # les épreuves (« proof ») sont corrigées ensuite
    racine = ET.fromstring(c.obtenir("au", f"{OA}{jour}.xml", pause=PAUSE, jours=7 if recent else None).encode("utf-8"))
    return [{"orateur": e.get("speakername") or "", "parti": "", "texte": c.plat(" ".join(e.itertext()))}
            for e in racine.iter("speech")]


def chercher(expression: str, debut: int = 2000, fin: int = 2026, complement: bool = True) -> dict:
    """Prises de parole à la Chambre des représentants qui contiennent l'expression exacte, par année civile."""
    import polars as pl
    ans = c.annees(debut, fin)
    par_an = {a: 0 for a in ans}
    if not ans:
        return {"par_an": par_an, "premiere": None, "exemples": [], "limites": "Période vide."}
    motif = c.motif(expression)
    trouve = (_lignes(ans[0], ans[-1]).filter(pl.col("body").str.contains(_motif_rust(expression)))
              .select("date", "order", "name", "displayName", "partyAbbrev", "body", "ecrit")
              .sort("date", "order").collect())
    occurrences, ecrits = [], 0
    for r in trouve.iter_rows(named=True):
        texte = c.plat(r["body"])
        m = motif.search(texte)
        if not m:
            continue
        if r["ecrit"]:
            ecrits += 1
            continue
        jour = str(r["date"])
        occurrences.append({"date": jour, "orateur": r["displayName"] or r["name"] or "",
                            "parti": str(r["partyAbbrev"] or ""), "url": _lien(jour),
                            "extrait": c.extrait(texte, m.start(), m.end())})
    limite, n_complement, jours = _fin_corpus(), 0, []
    if complement and ans[-1] >= int(limite[:4]):
        jours = _jours_complement(limite, ans[0], ans[-1])
        for jour in jours:
            for p in _prises_complement(jour):
                m = motif.search(p["texte"])
                if m:
                    n_complement += 1
                    occurrences.append({"date": jour, "orateur": p["orateur"], "parti": "", "url": _lien(jour),
                                        "extrait": c.extrait(p["texte"], m.start(), m.end())})
    for o in occurrences:
        par_an[int(o["date"][:4])] += 1
    suite = (f"après cette date, {n_complement} occurrence(s) viennent de {len(jours)} jour(s) de séance republiés par "
             f"OpenAustralia (reprise non officielle du Hansard, parti non renseigné, découpage un peu différent : "
             f"l'année {limite[:4]} mêle les deux sources)" if complement else
             "rien n'est compté après cette date (complément OpenAustralia désactivé)")
    return {"par_an": par_an,
            "premiere": occurrences[0] if occurrences else None,
            "exemples": occurrences[::-1][:5],
            "limites": (f"Compte des prises de parole à la Chambre des représentants (interruptions, tours du président "
                        f"et Federation Chamber compris), d'après le jeu universitaire Katz-Alexander tiré du Hansard "
                        f"officiel, qui s'arrête au {limite} ; {suite} ; {ecrits} question(s) ou réponse(s) écrite(s) "
                        f"laissée(s) de côté ; le Sénat n'est pas couvert ; le lien mène au Hansard officiel du jour "
                        f"entier (ParlInfo, qui ne s'ouvre que dans un navigateur).")}


def volume(debut: int = 2000, fin: int = 2026, complement: bool = True) -> dict | None:
    """Nombre total de prises de parole par an (mêmes règles que `chercher`, questions écrites exclues)."""
    import polars as pl
    ans = c.annees(debut, fin)
    par_an = {a: 0 for a in ans}
    if not ans:
        return par_an
    t = (_lignes(ans[0], ans[-1]).filter(~pl.col("ecrit")).group_by(pl.col("date").dt.year().alias("an"))
         .agg(pl.len().alias("n")).collect())
    for r in t.iter_rows(named=True):
        par_an[r["an"]] += r["n"]
    limite = _fin_corpus()
    if complement and ans[-1] >= int(limite[:4]):
        for jour in _jours_complement(limite, ans[0], ans[-1]):
            par_an[int(jour[:4])] += len(_prises_complement(jour))
    return par_an


def extraits(expression, annee: int, combien: int = 120, complement: bool = True, sigles=None) -> list[dict]:
    """Jusqu'à `combien` prises de parole de l'année civile qui contiennent l'expression exacte, réparties sur toute
    l'année : toutes celles du jeu universitaire (questions et réponses écrites écartées) sont relevées par date et
    ordre de séance, complétées après la fin du jeu par les séances d'OpenAustralia si `complement` (comme dans
    `chercher`), puis on en tire un échantillon régulier. Extrait d'environ 600 caractères autour de l'expression ;
    le lien mène au Hansard officiel du jour entier.
    `expression` est le nom cherché (ou une liste de formes du nom). `sigles`, en option, est une liste de sigles
    cherchés en plus, en capitales et isolés (voir `x.motif_sigles`) : une prise de parole est alors gardée si elle a le nom ou
    un sigle, l'extrait est centré sur la première forme rencontrée, et chaque fiche porte « forme » (« nom »,
    « sigle » ou « les deux »). Sans `sigles`, rien ne change."""
    import polars as pl
    if annee not in c.annees(annee, annee):
        return []
    noms, msig = x.noms(expression), x.motif_sigles(sigles)
    motifs = [c.motif(n) for n in noms]
    filtre = pl.col("body").str.contains(_motif_rust(noms[0]))
    for n in noms[1:]:
        filtre = filtre | pl.col("body").str.contains(_motif_rust(n))
    if msig is not None:   # premier tri dans polars, contrôle exact (casse, isolement) juste après
        filtre = filtre | pl.col("body").str.contains(x.motif_sigles_polars(sigles))
    trouve = (_lignes(annee, annee).filter(filtre)
              .select("date", "order", "name", "displayName", "partyAbbrev", "body", "ecrit")
              .sort("date", "order").collect())

    def reperer(texte: str):
        nom = min((x.portee(m) for mo in motifs if (m := mo.search(texte))), default=None)
        return x.premiere(nom, x.portee(msig.search(texte)) if msig else None)

    occurrences = []
    for r in trouve.iter_rows(named=True):
        texte = c.plat(r["body"])
        if (o := reperer(texte)) and not r["ecrit"]:
            occurrences.append((str(r["date"]), r["displayName"] or r["name"] or "", str(r["partyAbbrev"] or ""), texte, *o))
    limite = _fin_corpus()
    if complement and annee >= int(limite[:4]):
        for jour in _jours_complement(limite, annee, annee):
            for p in _prises_complement(jour):
                if o := reperer(p["texte"]):
                    occurrences.append((jour, p["orateur"], "", p["texte"], *o))
    return [x.fiche(jour, orateur, parti, _lien(jour), x.passage(texte, a, b), forme if msig else None)
            for jour, orateur, parti, texte, a, b, forme in x.repartir(occurrences, combien, forme=(lambda t: t[6]) if msig else None)]


if __name__ == "__main__":
    expr = sys.argv[1] if len(sys.argv) > 1 else "Global South"
    d, f = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (2012, 2026)
    print(json.dumps(chercher(expr, d, f), ensure_ascii=False, indent=1))
