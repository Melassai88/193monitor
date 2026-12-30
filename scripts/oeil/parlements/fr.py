"""France - Assemblée nationale, comptes rendus intégraux de la séance publique.

Source : archives open data « Syceron brut » de l'Assemblée nationale, une par
législature (15e, 16e, 17e), un XML par séance. Tout est téléchargé une fois dans
`input/parlements/fr/`, puis rangé dans un index local (parquet) : une ligne par
prise de parole. La recherche se fait dans cet index : le comptage est exact sur
la période couverte.

    python scripts/oeil/parlements/fr.py index        # (re)construit l'index
    python scripts/oeil/parlements/fr.py "Sud global" # essai
"""
from __future__ import annotations

import json
import re
import time
import sys
import zipfile
from pathlib import Path

import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _commun as c  # noqa: E402
import _extraits as x  # noqa: E402

NOM = "France"
CHAMBRE = "Assemblée nationale"
LANGUE = "fr"
SOURCE = "https://data.assemblee-nationale.fr/travaux-parlementaires/debats"

DOSSIER = c.DONNEES / "fr"
INDEX = DOSSIER / "interventions.parquet"
DEPOT = "https://data.assemblee-nationale.fr/static/openData/repository"
# La 14e législature (2012-2017) n'a pas d'archive de débats en open data
# (vérifié le 16/11/2026 : 404 sur le dépôt, rien dans la page « archives 14e »).
LEGISLATURES = (17,)
ACTEURS = f"{DEPOT}/17/amo/tous_acteurs_mandats_organes_xi_legislature/AMO30_tous_acteurs_tous_mandats_tous_organes_historique.json.zip"
ESPACE = "{http://schemas.assemblee-nationale.fr/referentiel}"


# --- Téléchargement ----------------------------------------------------------

def _telecharger(url: str, cible: Path) -> Path:
    """Gros fichier, écrit par morceaux ; reprise si le transfert casse."""
    import time

    if cible.exists() and time.time() - cible.stat().st_mtime < 20 * 3600 and zipfile.is_zipfile(cible):
        return cible
    cible.parent.mkdir(parents=True, exist_ok=True)
    partiel = cible.with_suffix(cible.suffix + ".part")
    for essai in range(8):
        fait = partiel.stat().st_size if partiel.exists() else 0
        entetes = {"Range": f"bytes={fait}-"} if fait else {}
        try:
            with c.session().get(url, headers=entetes, stream=True, timeout=120) as rep:
                if rep.status_code == 429:
                    time.sleep(30)
                    continue
                if rep.status_code == 416:  # déjà complet
                    break
                rep.raise_for_status()
                if "html" in rep.headers.get("content-type", ""):          # page de maintenance servie à la place du fichier
                    partiel.unlink(missing_ok=True)
                    raise SystemExit("site de l'Assemblée nationale en maintenance")
                mode = "ab" if rep.status_code == 206 else "wb"
                with open(partiel, mode) as f:
                    for bloc in rep.iter_content(1 << 20):
                        f.write(bloc)
            if zipfile.is_zipfile(partiel):
                break
        except Exception:
            time.sleep(5)
    if not zipfile.is_zipfile(partiel):
        raise RuntimeError(f"Téléchargement incomplet : {url}")
    partiel.rename(cible)
    return cible


def _archive(legislature: int) -> Path:
    return _telecharger(
        f"{DEPOT}/{legislature}/vp/syceronbrut/syseron.xml.zip",
        DOSSIER / f"syseron_{legislature}.xml.zip",
    )


# --- Groupes politiques (fichier des acteurs et mandats) ----------------------

def _liste(x) -> list:
    return x if isinstance(x, list) else ([] if x is None else [x])


def _charger_acteurs() -> tuple[dict, dict]:
    """noms[PAxxx] = « Prénom Nom » ; groupes[PAxxx] = [(début, fin, sigle)]."""
    archive = _telecharger(ACTEURS, DOSSIER / "amo_historique.json.zip")
    z = zipfile.ZipFile(archive)
    sigles: dict[str, str] = {}
    for nom in z.namelist():
        if "/organe/" in nom:
            o = json.loads(z.read(nom))["organe"]
            if o.get("codeType") == "GP":
                sigles[o["uid"]] = o.get("libelleAbrev") or o.get("libelleAbrege") or o.get("libelle")
    noms: dict[str, str] = {}
    groupes: dict[str, list] = {}
    for nom in z.namelist():
        if "/acteur/" not in nom:
            continue
        a = json.loads(z.read(nom))["acteur"]
        uid = a["uid"]["#text"] if isinstance(a["uid"], dict) else a["uid"]
        ident = a["etatCivil"]["ident"]
        noms[uid] = f"{ident.get('prenom', '')} {ident.get('nom', '')}".strip()
        periodes = []
        for m in _liste((a.get("mandats") or {}).get("mandat")):
            ref = (m.get("organes") or {}).get("organeRef")
            if m.get("typeOrgane") == "GP" and ref in sigles:
                periodes.append((m.get("dateDebut") or "", m.get("dateFin") or "9999", sigles[ref]))
            elif m.get("typeOrgane") in ("GOUVERNEMENT", "MINISTERE"):
                periodes.append((m.get("dateDebut") or "", m.get("dateFin") or "9999", "Gouvernement"))
        groupes[uid] = periodes
    return noms, groupes


def _groupe(periodes: list, jour: str) -> str | None:
    trouves = [s for d, f, s in periodes if d <= jour <= f]
    if not trouves:
        return None
    # un ministre garde parfois un rattachement de groupe : le Gouvernement prime
    return "Gouvernement" if "Gouvernement" in trouves else trouves[-1]


# --- Index -------------------------------------------------------------------

def _texte(noeud) -> str:
    morceaux = []
    for e in noeud.iter():
        if e.tag == ESPACE + "br":
            morceaux.append("\n")
        if e.text:
            morceaux.append(e.text)
        if e is not noeud and e.tail:
            morceaux.append(e.tail)
    return re.sub(r"[ \t ]+", " ", "".join(morceaux)).strip()


def construire_index() -> pl.DataFrame:
    """Lit les archives et écrit `interventions.parquet` : une ligne par prise de
    parole qui a un orateur (les titres et les indications de séance sont écartés)."""
    from lxml import etree

    noms, groupes = _charger_acteurs()
    lignes = []
    for legislature in LEGISLATURES:
        z = zipfile.ZipFile(_archive(legislature))
        for fichier in z.namelist():
            if not fichier.endswith(".xml"):
                continue
            racine = etree.fromstring(z.read(fichier))
            uid = racine.findtext(ESPACE + "uid")
            # une séance de la 15e est rangée par erreur dans l'archive de la 16e
            # (CRSANR5L16S2021O1N144, 1er février 2021) : elle ferait doublon
            ref = re.search(r"L(\d+)", racine.findtext(ESPACE + "seanceRef") or "")
            if ref and int(ref.group(1)) != legislature:
                continue
            brut = racine.findtext(f"{ESPACE}metadonnees/{ESPACE}dateSeance") or ""
            jour = f"{brut[:4]}-{brut[4:6]}-{brut[6:8]}"
            page = f"https://www.assemblee-nationale.fr/dyn/{legislature}/comptes-rendus/seance/{uid}"
            for p in racine.iter(ESPACE + "paragraphe"):
                orateur = p.find(f"{ESPACE}orateurs/{ESPACE}orateur")
                bloc = p.find(ESPACE + "texte")
                if orateur is None or bloc is None:
                    continue
                texte = _texte(bloc)
                nom = re.sub(r"\s+", " ", orateur.findtext(ESPACE + "nom") or "").strip()
                if not texte or not nom:
                    continue
                acteur = p.get("id_acteur") or ("PA" + (orateur.findtext(ESPACE + "id") or ""))
                sigle = _groupe(groupes.get(acteur, []), jour)
                entre = re.search(r"\(([^()]+)\)\s*$", nom)
                collectif = re.search(r"députés? du groupe (\S+)", nom)
                if sigle is None and entre:
                    sigle = entre.group(1)
                elif sigle is None and collectif:
                    sigle = collectif.group(1)
                if re.match(r"(M\.|Mme) l[ea] président", nom) and acteur in noms:
                    nom = f"{nom} ({noms[acteur]})"
                lignes.append({
                    "date": jour,
                    "legislature": legislature,
                    "seance": uid,
                    "id": p.get("id_syceron"),
                    "orateur": nom,
                    "groupe": sigle,
                    "qualite": (orateur.findtext(ESPACE + "qualite") or "").strip() or None,
                    "texte": texte,
                    "texte_plie": c.plier(texte),
                    "url": f"{page}#{p.get('id_syceron')}",
                })
    df = pl.DataFrame(lignes).sort(["date", "seance"], maintain_order=True)
    df.write_parquet(INDEX, compression="zstd")
    return df


_cache_index: pl.DataFrame | None = None


def _index() -> pl.DataFrame:
    global _cache_index
    if _cache_index is None:
        _cache_index = pl.read_parquet(INDEX) if INDEX.exists() and time.time() - INDEX.stat().st_mtime < 20 * 3600 else construire_index()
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
    """Prises de parole en séance publique qui contiennent l'expression exacte
    (casse, accents, apostrophes et espaces insécables neutralisés)."""
    df = _index()
    premier, dernier = couverture()
    trouve = (
        df.filter(pl.col("date").str.slice(0, 4).cast(pl.Int32).is_between(debut, fin))
        .filter(pl.col("texte_plie").str.contains(c.motif(expression)))
        .sort("date", maintain_order=True)
    )
    # contrôle : l'expression est bien dans le texte d'origine de chaque ligne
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
            f"Séance publique de l'Assemblée nationale du {premier} au {dernier} seulement "
            "(15e, 16e et 17e législatures) : rien avant juin 2017, ni le Sénat, ni les "
            "commissions, ni les questions écrites ; la première et la dernière année sont "
            "incomplètes ; une prise de parole compte une fois même si l'expression y revient."
        ),
    }


def volume(debut: int = 2000, fin: int = 2026) -> dict | None:
    """Nombre de prises de parole par an dans l'index (même unité que `chercher`)."""
    df = _index()
    compte = (
        df.with_columns(an=pl.col("date").str.slice(0, 4).cast(pl.Int32))
        .filter(pl.col("an").is_between(debut, fin))
        .group_by("an").len().sort("an")
    )
    return {an: n for an, n in compte.iter_rows()}


def extraits(expression, annee: int, combien: int = 120, sigles=None) -> list[dict]:
    """Jusqu'à `combien` prises de parole de l'année civile qui contiennent l'expression exacte, réparties sur toute
    l'année : toutes celles de l'index local sont relevées et triées par date, puis on en tire un échantillon régulier.
    Même forme que les exemples de `chercher`, avec un extrait d'environ 600 caractères autour de l'expression.
    `expression` est le nom cherché (ou une liste de formes du nom). `sigles`, en option, est une liste de sigles
    cherchés en plus, en capitales et isolés (voir `x.motif_sigles`) : une prise de parole est alors gardée si elle a le nom ou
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
        print(json.dumps(chercher(sys.argv[1] if sys.argv[1:] else "Sud global", 2012, 2026), ensure_ascii=False, indent=1))
        print(volume(2012, 2026))
