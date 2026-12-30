"""Allemagne : prises de parole en séance plénière du Bundestag (Plenarprotokolle).

Source : l'API DIP du Bundestag (search.dip.bundestag.de) donne la liste des comptes rendus et leurs adresses ;
le texte vient du XML officiel de dserver.bundestag.de (depuis la 18e législature, fin 2013), découpé en prises de
parole. Avant, pas de XML : on prend le texte brut de l'API DIP, découpé sur les lignes d'orateur (heuristique).
L'API DIP ne cherche pas dans le texte : chaque compte rendu est téléchargé une fois, découpé et rangé dans
`input/parlements/de/protokolle/`, puis la recherche se fait en local. Le premier appel sur une période est donc
long (un fichier par séance, environ 65 par an), les suivants prennent quelques secondes.

La clé d'API est la clé PUBLIQUE que le Bundestag publie pour tous sur https://dip.bundestag.de/über-dip/hilfe/api
(lue sur cette page le 16/11/2026, annoncée valable jusqu'à fin mai 2027). Si elle expire, relire la page et poser
la nouvelle dans la variable d'environnement DIP_API_KEY.

    python scripts/oeil/parlements/de.py "Globaler Süden" 2012 2026
    python scripts/oeil/parlements/de.py "Global* Süden*" 2012 2026     # toutes les formes déclinées
"""
import gzip
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

try:
    from . import _debrin as c
    from . import _extraits as x
except ImportError:  # exécution directe du fichier
    import _debrin as c
    import _extraits as x

NOM = "Allemagne"
CHAMBRE = "Bundestag"
LANGUE = "de"
SOURCE = "https://dip.bundestag.de/"

API = "https://search.dip.bundestag.de/api/v1"
CLE_PUBLIQUE = "R2BZaee.DjdCyihKZMf8AOjtScubP2EVydegzjmBIQ"   # publiée par le Bundestag, voir l'en-tête du fichier
PAUSE = 0.6
VERSION = 1   # à augmenter si le découpage change : les fichiers rangés sont alors refaits

_FRAKTIONEN = r"CDU/CSU|SPD|FDP|DIE LINKE|Die Linke|BÜNDNIS 90/DIE GRÜNEN|AfD|BSW|fraktionslos|LKR|Die PARTEI|SSW"
# Ligne d'orateur dans le texte brut (17e législature) : président de séance, député (groupe), membre du gouvernement.
_ORATEUR = re.compile(
    r"^(?:"
    r"(?P<pres>(?:Alterspräsident(?:in)?|Vizepräsident(?:in)?|Präsident(?:in)?) [^\n:]{3,60})"
    rf"|(?P<dep>[^\n:()]{{3,70}}(?: \([^\n()]{{2,40}}\))?) \((?P<parti>{_FRAKTIONEN})\)"
    r"|(?P<gouv>[^\n:,()]{3,60}, (?:Bundes|Parl\.|Staats|Beauftragte|Wehrbeauftragte|Minister|Senator|Bürgermeister)"
    r"[^\n:]{0,90}(?:\n[^\n:]{1,70})?)"
    r"):[ \t]*$", re.MULTILINE)


def _entetes() -> dict:
    return {"Authorization": "ApiKey " + os.environ.get("DIP_API_KEY", CLE_PUBLIQUE)}


def _liste(annee: int) -> list[dict]:
    """Comptes rendus de séance plénière du Bundestag d'une année (métadonnées DIP), du plus ancien au plus récent."""
    docs, curseur = [], None
    frais = 24 if annee >= c.annee_en_cours() else None
    while True:
        p = {"f.zuordnung": "BT", "f.datum.start": f"{annee}-01-01", "f.datum.end": f"{annee}-12-31"}
        if curseur:
            p["cursor"] = curseur
        d = json.loads(c.obtenir("de", f"{API}/plenarprotokoll", p, pause=PAUSE, age_max=frais, entetes=_entetes()))
        if "documents" not in d:
            raise RuntimeError(f"réponse inattendue de l'API DIP : {str(d)[:300]}")
        docs += d["documents"]
        if not d["documents"] or d.get("cursor") == curseur or len(docs) >= d.get("numFound", 0):
            break
        curseur = d["cursor"]
    vus, propres = set(), []
    for x in docs:
        if x["id"] in vus or x.get("herausgeber") != "BT":
            continue
        vus.add(x["id"])
        f = x.get("fundstelle") or {}
        propres.append({"id": x["id"], "numero": x["dokumentnummer"], "date": x["datum"],
                        "pdf": f.get("pdf_url") or "", "xml": f.get("xml_url") or ""})
    return sorted(propres, key=lambda x: (x["date"], x["numero"]))


def _nom_xml(redner: ET.Element | None) -> tuple[str, str]:
    if redner is None or redner.find("name") is None:
        return "", ""
    n = redner.find("name")
    g = lambda k: (n.findtext(k) or "").strip()
    orateur = " ".join(filter(None, [g("titel"), g("vorname"), g("namenszusatz"), g("nachname")]))
    role = g("rolle/rolle_lang") or g("rolle/rolle_kurz")
    if role:
        orateur += f" ({role})"
    return orateur, g("fraktion")


def _tours_xml(xml: str) -> list[list[str]]:
    """Prises de parole [orateur, groupe, texte] du déroulé de séance. Les interjections (<kommentar>) sont écartées :
    elles ne sont pas la parole de l'orateur. Les annexes (discours remis par écrit, réponses écrites) ne sont pas lues."""
    racine = ET.fromstring(xml.lstrip("﻿"))
    sv = racine.find("sitzungsverlauf")
    if sv is None:
        raise ValueError("pas de <sitzungsverlauf>")
    tours: list[list[str]] = []

    def parcourir(e: ET.Element) -> None:
        for k in e:
            if k.tag == "kommentar":
                continue
            if k.tag == "p" and k.get("klasse") == "redner":
                tours.append([*_nom_xml(k.find("redner")), ""])
            elif k.tag == "name":   # tour du président de séance : « Präsidentin Bärbel Bas: »
                tours.append([c.plat("".join(k.itertext())).rstrip(":").strip(), "", ""])
            elif k.tag == "p":
                if tours:
                    tours[-1][2] += " " + "".join(k.itertext())
            else:
                parcourir(k)

    parcourir(sv)
    return [[o, p, c.plat(t)] for o, p, t in tours if c.plat(t)]


def _tours_texte(texte: str) -> list[list[str]]:
    """Découpage du texte brut (17e législature) sur les lignes d'orateur. Heuristique : une ligne d'orateur manquée
    rattache la prise de parole à l'orateur précédent ; les interjections entre parenthèses restent dans le texte."""
    a = texte.find("Beginn:")
    b = texte.rfind("(Schluss")
    corps = texte[a if a >= 0 else 0: b if b > a else len(texte)]
    marques = list(_ORATEUR.finditer(corps))
    tours = []
    for i, m in enumerate(marques):
        fin = marques[i + 1].start() if i + 1 < len(marques) else len(corps)
        orateur = c.plat(m.group("pres") or m.group("dep") or m.group("gouv") or "")
        tours.append([orateur, m.group("parti") or "", c.plat(corps[m.end():fin])])
    return [t for t in tours if t[2]]


def _protocole(doc: dict) -> dict:
    """Compte rendu découpé, lu dans `input/parlements/de/protokolle/` ou téléchargé puis rangé."""
    fichier = c.dossier("de", "protokolle") / (doc["numero"].replace("/", "-") + ".json.gz")
    if fichier.exists():
        with gzip.open(fichier, "rt", encoding="utf-8") as f:
            d = json.load(f)
        if d.get("version") == VERSION:
            return d
    mode, tours = "xml", []
    if doc["xml"]:
        try:
            tours = _tours_xml(c.obtenir("de", doc["xml"], pause=PAUSE, cache=False))
        except (RuntimeError, ValueError, ET.ParseError):
            tours = []
    if not tours:
        mode = "texte"
        d = json.loads(c.obtenir("de", f"{API}/plenarprotokoll-text/{doc['id']}", pause=PAUSE, cache=False, entetes=_entetes()))
        tours = _tours_texte(d.get("text") or "")
    d = {"version": VERSION, **doc, "mode": mode, "tours": tours}
    # Une séance récente encore sans XML n'est pas rangée : elle sera relue quand le XML officiel sera publié.
    if tours and (mode == "xml" or doc["date"] < "2014"):
        with gzip.open(fichier, "wt", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
    return d


def _corpus(ans: list[int], suivi: bool = False):
    for a in ans:
        docs = _liste(a)
        for i, doc in enumerate(docs):
            if suivi and i % 20 == 0:
                print(f"  {a} : {i}/{len(docs)} séances", file=sys.stderr, flush=True)
            yield a, _protocole(doc)


def chercher(expression: str, debut: int = 2000, fin: int = 2026) -> dict:
    """Prises de parole en séance plénière qui contiennent l'expression exacte, par année civile."""
    ans = c.annees(debut, fin)
    par_an = {a: 0 for a in ans}
    if not ans:
        return {"par_an": par_an, "premiere": None, "exemples": [], "limites": "Période vide."}
    motif = c.motif(expression)
    occurrences, seances, brut, vides = [], 0, 0, 0
    for a, p in _corpus(ans, suivi=sys.stderr.isatty()):
        seances += 1
        brut += p["mode"] == "texte"
        vides += not p["tours"]
        for orateur, parti, texte in p["tours"]:
            m = motif.search(texte)
            if m:
                par_an[a] += 1
                occurrences.append({"date": p["date"], "orateur": orateur, "parti": parti, "url": p["pdf"],
                                    "extrait": c.extrait(texte, m)})
    decline = "" if "*" in expression else (
        " L'allemand décline : la forme exacte demandée ne couvre pas ses variantes (« Globalen Südens ») ; "
        "une étoile en fin de mot les ouvre (« Global* Süden* »).")
    return {"par_an": par_an,
            "premiere": occurrences[0] if occurrences else None,
            "exemples": occurrences[::-1][:5],
            "limites": (f"Compte des prises de parole en séance plénière du Bundestag (tours du président de séance et "
                        f"questions intercalées compris, interjections exclues), cherchées dans {seances} comptes rendus "
                        f"relus en entier ; {brut} d'entre eux (17e législature, jusqu'à fin 2013, et séances toutes récentes sans XML) ne sont lus qu'en texte brut, découpé par "
                        f"heuristique sur les lignes d'orateur, interjections incluses ; {vides} compte(s) rendu(s) sans "
                        f"texte exploitable. Non couverts : discours remis par écrit en annexe, réponses écrites, "
                        f"commissions, Bundesrat. Le lien mène au PDF de la séance entière.{decline}")}


def volume(debut: int = 2000, fin: int = 2026) -> dict | None:
    """Nombre total de prises de parole par an (même découpage que `chercher`). Peu coûteux une fois les comptes
    rendus rangés ; au premier appel, il les télécharge tous."""
    ans = c.annees(debut, fin)
    total = {a: 0 for a in ans}
    for a, p in _corpus(ans):
        total[a] += len(p["tours"])
    return total


def extraits(expression, annee: int, combien: int = 120, sigles=None) -> list[dict]:
    """Jusqu'à `combien` prises de parole de l'année civile qui contiennent l'expression (étoile admise en fin de mot),
    réparties sur toute l'année : toutes celles des comptes rendus de l'année sont relevées dans l'ordre des séances,
    puis on en tire un échantillon régulier. Même forme que les exemples de `chercher`, avec un extrait d'environ
    600 caractères autour de l'expression. Le lien mène au PDF de la séance entière.
    `expression` est le nom cherché (ou une liste de formes du nom). `sigles`, en option, est une liste de sigles
    cherchés en plus, en capitales et isolés (voir `x.motif_sigles`) : une prise de parole est alors gardée si elle a le nom ou
    un sigle, l'extrait est centré sur la première forme rencontrée, et chaque fiche porte « forme » (« nom »,
    « sigle » ou « les deux »). Sans `sigles`, rien ne change."""
    motifs, msig = [c.motif(n) for n in x.noms(expression)], x.motif_sigles(sigles)
    occurrences = []
    for _, p in _corpus(c.annees(annee, annee)):
        for orateur, parti, texte in p["tours"]:
            nom = min((x.portee(m) for mo in motifs if (m := mo.search(texte))), default=None)
            if r := x.premiere(nom, x.portee(msig.search(texte)) if msig else None):
                occurrences.append((p, orateur, parti, texte, *r))
    return [x.fiche(p["date"], orateur, parti, p["pdf"], x.passage(texte, a, b), forme if msig else None)
            for p, orateur, parti, texte, a, b, forme in x.repartir(occurrences, combien, forme=(lambda t: t[6]) if msig else None)]


if __name__ == "__main__":
    expr = sys.argv[1] if len(sys.argv) > 1 else "Globaler Süden"
    d, f = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (2012, 2026)
    print(json.dumps(chercher(expr, d, f), ensure_ascii=False, indent=1))
