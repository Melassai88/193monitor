"""Italie - Camera dei deputati, resoconti stenografici dell'Assemblea.

Le point d'accès SPARQL (dati.camera.it) décrit chaque intervention (orateur,
séance, lien) mais n'en porte PAS le texte. Le texte vient du compte rendu
sténographique officiel en XML, un fichier par séance, servi par
documenti.camera.it depuis la XVe législature (2006). Les séances sont
téléchargées une fois (cache disque), puis rangées dans un index local (parquet) :
une ligne par intervention. Le groupe de l'orateur vient du SPARQL (adhésions
datées des députés).

    python scripts/oeil/parlements/it.py index          # télécharge ce qui manque et (re)construit l'index
    python scripts/oeil/parlements/it.py "Sud globale"  # essai
"""
from __future__ import annotations

import json
import re
import time
import sys
from pathlib import Path

import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _commun as c  # noqa: E402
import _extraits as x  # noqa: E402

NOM = "Italie"
CHAMBRE = "Chambre des députés"
LANGUE = "it"
SOURCE = "https://www.camera.it/leg19/207"

DOSSIER = c.DONNEES / "it"
INDEX = DOSSIER / "interventions.parquet"
DOCUMENT = "https://documenti.camera.it/apps/commonServices/getDocumento.ashx"
SPARQL = "https://dati.camera.it/sparql"
LEGISLATURES = (19,)  # pas de XML avant la XVe (vérifié sur la XIIIe et la XIVe)
COURANTE = 19
TROUS_MAX = 8  # numéros absents de suite avant de considérer la législature finie


# --- Téléchargement des séances ----------------------------------------------

def _seance(legislature: int, numero: int, frais: bool = False) -> bytes | None:
    """XML d'une séance, ou None si ce numéro n'existe pas (le serveur renvoie
    alors une petite page HTML « Risolutore » avec un statut 200)."""
    corps = c.recuperer(
        DOCUMENT, "it",
        params={"sezione": "assemblea", "tipoDoc": "formato_xml", "tipologia": "stenografico",
                "idNumero": f"{numero:04d}", "idLegislatura": legislature},
        delai=0.4, frais=frais,
    )
    if not corps or b"<seduta" not in corps[:2000]:
        return None
    return corps


def _seances(legislature: int, bavard: bool = False):
    """Parcourt les numéros de séance jusqu'à TROUS_MAX absents de suite. Pour la
    législature en cours, les absents de la fin sont redemandés au serveur."""
    numero, trous = 585, []          # la séance 586 ouvre janvier 2026
    while len(trous) < TROUS_MAX:
        numero += 1
        corps = _seance(legislature, numero)
        if corps is None:
            trous.append(numero)
            continue
        trous = []
        if bavard and numero % 50 == 0:
            print(f"  législature {legislature} : séance {numero}", flush=True)
        yield numero, corps
    if legislature == COURANTE:
        for n in trous:
            corps = _seance(legislature, n, frais=True)
            if corps is not None:
                yield n, corps


# --- Groupes (SPARQL) --------------------------------------------------------

def _groupes(legislature: int) -> dict[str, list]:
    """groupes[id du député] = [(début, fin, groupe)] pour une législature."""
    requete = f"""
    PREFIX ocd: <http://dati.camera.it/ocd/>
    PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
    SELECT DISTINCT ?d ?debut ?fin ?nom ?sigle WHERE {{
      ?d a ocd:deputato ; ocd:rif_leg <http://dati.camera.it/ocd/legislatura.rdf/repubblica_{legislature}> ;
         ocd:aderisce ?a .
      ?a ocd:rif_gruppoParlamentare ?g ; ocd:startDate ?debut .
      OPTIONAL {{ ?a ocd:endDate ?fin }}
      OPTIONAL {{ ?g ocd:sigla ?sigle }}
      OPTIONAL {{ ?g <http://purl.org/dc/terms/alternative> ?nom }}
      OPTIONAL {{ ?g rdfs:label ?nom }}
    }}"""
    corps = c.recuperer(SPARQL, "it", params={"query": requete, "format": "application/sparql-results+json"}, delai=1.0)
    sortie: dict[str, list] = {}
    for b in json.loads(corps)["results"]["bindings"]:
        m = re.search(r"/d(\d+)_\d+$", b["d"]["value"])
        if not m:
            continue
        nom = (b.get("sigle") or b.get("nom") or {}).get("value", "")
        nom = re.sub(r"\s*\(\d{2}\.\d{2}\.\d{4}.*?\)\s*$", "", nom).strip()
        periode = (b["debut"]["value"], b.get("fin", {}).get("value") or "99999999", nom)
        if periode not in sortie.setdefault(m.group(1), []):
            sortie[m.group(1)].append(periode)
    return sortie


def _groupe(periodes: list, jour: str) -> str | None:
    compact = jour.replace("-", "")
    trouves = [g for d, f, g in sorted(periodes) if d <= compact <= f]
    return trouves[-1] if trouves else None


# --- Index -------------------------------------------------------------------

def _texte(noeud) -> str:
    return re.sub(r"\s+", " ", "".join(noeud.itertext())).strip()


def _nom(nominativo) -> str:
    """« FORNARO Federico » -> « Federico Fornaro » ; sinon le libellé imprimé."""
    brut = (nominativo.get("cognomeNome") or "").strip()
    m = re.match(r"^([A-ZÀ-Ý' \-]+?)\s+([A-ZÀ-Ý][a-zà-ÿ].*)$", brut)
    if m:
        return f"{m.group(2)} {m.group(1).title()}"
    return brut or _texte(nominativo).title()


def _page(legislature: int, numero: int) -> str:
    """Compte rendu sténographique de la séance sur le site de la Chambre
    (adresses vérifiées le 16/11/2026 ; la XVe n'a pas d'ancre par intervention)."""
    if legislature >= 17:
        return f"https://www.camera.it/leg{legislature}/410?idSeduta={numero:04d}&tipo=stenografico"
    if legislature == 16:
        return f"https://leg16.camera.it/410?idSeduta={numero:04d}&tipo=stenografico"
    return (f"https://leg15.camera.it/resoconti/resoconto_completo.asp?idSeduta={numero:04d}"
            "&resoconto=stenografico&indice=completo&tit=0")


def construire_index(bavard: bool = True) -> pl.DataFrame:
    from lxml import etree

    DOSSIER.mkdir(parents=True, exist_ok=True)
    analyseur = etree.XMLParser(recover=True, huge_tree=True)
    lignes = []
    for legislature in LEGISLATURES:
        groupes = _groupes(legislature)
        for numero, corps in _seances(legislature, bavard):
            racine = etree.fromstring(corps, analyseur)
            if racine is None or racine.tag != "seduta":
                continue
            jour = f"{racine.get('anno')}-{int(racine.get('mese')):02d}-{int(racine.get('giorno')):02d}"
            page = _page(legislature, numero)
            for inter in racine.iter("intervento"):
                nominativo = inter.find(".//nominativo")
                if nominativo is None:
                    continue
                texte = _texte(inter)
                if not texte:
                    continue
                preside = _texte(nominativo).upper().startswith("PRESIDENTE")
                nom = _nom(nominativo)
                lignes.append({
                    "date": jour,
                    "legislature": legislature,
                    "seance": numero,
                    "id": inter.get("id"),
                    "orateur": f"{nom} (présidence)" if preside else nom,
                    "groupe": _groupe(groupes.get(nominativo.get("id") or "", []), jour),
                    "texte": texte,
                    "texte_plie": c.plier(texte),
                    "url": page if legislature == 15 else f"{page}#sed{numero:04d}.stenografico.{inter.get('id')}",
                })
    df = pl.DataFrame(lignes).sort(["date", "seance"], maintain_order=True)
    df.write_parquet(INDEX, compression="zstd")
    return df


_cache_index: pl.DataFrame | None = None


def _index() -> pl.DataFrame:
    global _cache_index
    if _cache_index is None:
        _cache_index = pl.read_parquet(INDEX) if INDEX.exists() and time.time() - INDEX.stat().st_mtime < 20 * 3600 else construire_index(bavard=False)
    return _cache_index


def couverture() -> tuple[str, str]:
    df = _index()
    return df["date"].min(), df["date"].max()


# --- Interface ---------------------------------------------------------------

def _fiche(ligne: dict, expression: str) -> dict:
    return {
        "date": ligne["date"],
        "orateur": ligne["orateur"],
        "parti": ligne["groupe"],
        "url": ligne["url"],
        "extrait": c.extrait(ligne["texte"], expression),
    }


def chercher(expression: str, debut: int = 2000, fin: int = 2026) -> dict:
    """Interventions en séance (Assemblea) qui contiennent l'expression exacte
    (casse, accents, apostrophes et espaces neutralisés)."""
    df = _index()
    premier, dernier = couverture()
    trouve = (
        df.filter(pl.col("date").str.slice(0, 4).cast(pl.Int32).is_between(debut, fin))
        .filter(pl.col("texte_plie").str.contains(c.motif(expression)))
        .sort("date", maintain_order=True)
    )
    lignes = [l for l in trouve.to_dicts() if c.contient(l["texte"], expression)]
    par_an: dict[int, int] = {}
    for l in lignes:
        an = int(l["date"][:4])
        par_an[an] = par_an.get(an, 0) + 1
    annees = range(max(debut, int(premier[:4])), min(fin, int(dernier[:4])) + 1)
    par_an = {an: par_an.get(an, 0) for an in annees}
    return {
        "par_an": par_an,
        "premiere": _fiche(lignes[0], expression) if lignes else None,
        "exemples": [_fiche(l, expression) for l in lignes[::-1][:5]],
        "limites": (
            f"Séances plénières de la Chambre des députés du {premier} au {dernier} seulement "
            "(XVe à XIXe législature) : ni le Sénat, ni les commissions, ni les textes annexés "
            "(allegato A et B : motions, questions écrites) ; la dernière année est incomplète ; "
            "une intervention compte une fois même si l'expression y revient."
        ),
    }


def volume(debut: int = 2000, fin: int = 2026) -> dict | None:
    """Nombre d'interventions par an dans l'index (même unité que `chercher`)."""
    df = _index()
    compte = (
        df.with_columns(an=pl.col("date").str.slice(0, 4).cast(pl.Int32))
        .filter(pl.col("an").is_between(debut, fin))
        .group_by("an").len().sort("an")
    )
    return {an: n for an, n in compte.iter_rows()}


def extraits(expression, annee: int, combien: int = 120, sigles=None) -> list[dict]:
    """Jusqu'à `combien` interventions de l'année civile qui contiennent l'expression exacte, réparties sur toute
    l'année : toutes celles de l'index local sont relevées et triées par date, puis on en tire un échantillon régulier.
    Même forme que les exemples de `chercher`, avec un extrait d'environ 600 caractères autour de l'expression.
    `expression` est le nom cherché (ou une liste de formes du nom). `sigles`, en option, est une liste de sigles
    cherchés en plus, en capitales et isolés (voir `x.motif_sigles`) : une intervention est alors gardée si elle a le nom ou
    un sigle, l'extrait est centré sur la première forme rencontrée, et chaque fiche porte « forme » (« nom »,
    « sigle » ou « les deux »). Sans `sigles`, rien ne change."""
    noms, msig = x.noms(expression), x.motif_sigles(sigles)
    filtre = pl.col("texte_plie").str.contains(c.motif(noms[0]))
    for n in noms[1:]:
        filtre = filtre | pl.col("texte_plie").str.contains(c.motif(n))
    if msig is not None:   # premier tri dans polars, contrôle exact (casse, isolement) juste après
        filtre = filtre | pl.col("texte").str.contains(x.motif_sigles_polars(sigles))
    trouve = _index().filter(pl.col("date").str.starts_with(f"{annee}-")).filter(filtre).sort("date", maintain_order=True)
    lignes = []
    for l in trouve.to_dicts():
        nom = min((p for n in noms if (p := c.position(l["texte"], n))), default=None)
        r = x.premiere(nom, x.portee(msig.search(l["texte"])) if msig else None)
        if r:
            lignes.append((l, *r))
    return [x.fiche(l["date"], l["orateur"], l["groupe"], l["url"], x.passage(l["texte"], a, b), forme if msig else None)
            for l, a, b, forme in x.repartir(lignes, combien, forme=(lambda t: t[3]) if msig else None)]


if __name__ == "__main__":
    if sys.argv[1:] == ["index"]:
        d = construire_index()
        print(d.shape, couverture())
    else:
        print(json.dumps(chercher(sys.argv[1] if sys.argv[1:] else "Sud globale", 2012, 2026), ensure_ascii=False, indent=1))
        print(volume(2012, 2026))
