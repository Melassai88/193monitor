"""Pays-Bas : interventions en séance plénière de la Tweede Kamer (Handelingen).

Source : les Handelingen publiés sur officielebekendmakingen.nl, interrogés par le service de recherche ouvert
SRU de repository.overheid.nl (sans clé). La recherche plein texte rend des documents (un point d'ordre du jour
d'une séance) ; chaque document trouvé est téléchargé en XML et découpé en prises de parole, où l'on vérifie
l'expression exacte. L'OData de la Tweede Kamer ne sert pas ici : il ne cherche pas dans le texte des débats.

    python scripts/oeil/parlements/nl.py "mondiale Zuiden" 2012 2026
"""
import json
import re
import sys
import xml.etree.ElementTree as ET

try:
    from . import _nljpza as c
    from . import _extraits as x
except ImportError:  # exécution directe du fichier
    import _nljpza as c
    import _extraits as x

NOM = "Pays-Bas"
CHAMBRE = "Tweede Kamer"
LANGUE = "nl"
SOURCE = "https://www.officielebekendmakingen.nl/"

SRU = "https://repository.overheid.nl/sru"
BASE = ('c.product-area==officielepublicaties AND w.publicatienaam==Handelingen '
        'AND dt.creator=="Tweede Kamer der Staten-Generaal"')
PAUSE = 0.5
MAX_DOCUMENTS = 800   # au-delà, on ne télécharge plus les débats : comptage de documents, non relu
NS = {"sru": "http://docs.oasis-open.org/ns/search-ws/sruResponse", "dcterms": "http://purl.org/dc/terms/",
      "ow": "http://standaarden.overheid.nl/wetgeving/", "gzd": "http://standaarden.overheid.nl/sru"}


def _sru(requete: str, n: int = 0, depart: int = 1) -> ET.Element:
    x = c.obtenir("nl", SRU, {"query": requete, "maximumRecords": n, "startRecord": depart}, pause=PAUSE)
    racine = ET.fromstring(x.lstrip("﻿"))
    if racine.find("sru:numberOfRecords", NS) is None:
        raise RuntimeError(f"réponse SRU inattendue : {x[:300]}")
    return racine


def _requete(expression: str | None, debut: int, fin: int) -> str:
    q = f"{BASE} AND dt.date>={debut}-01-01 AND dt.date<={fin}-12-31"
    if expression:
        q += ' AND cql.textAndIndexes="' + expression.replace('"', " ").strip() + '"'
    return q


def _documents(expression: str, debut: int, fin: int) -> list[dict]:
    """Tous les documents que la recherche plein texte associe à l'expression (elle racinise : à vérifier ensuite)."""
    q, docs, depart = _requete(expression, debut, fin), [], 1
    while True:
        racine = _sru(q, 1000, depart)
        lot = racine.findall(".//sru:record", NS)
        for r in lot:
            ident = r.findtext(".//dcterms:identifier", "", NS)
            date = r.findtext(".//ow:datumVergadering", "", NS) or r.findtext(".//dcterms:date", "", NS)
            xml = next((u.text for u in r.findall(".//gzd:itemUrl", NS) if u.get("manifestation") == "xml"), None)
            page = next((u.text for u in r.findall(".//gzd:itemUrl", NS) if u.get("manifestation") == "html"), None)
            # Lien : la page HTML du dépôt officiel repository.overheid.nl (elle s'ouvre sans condition). L'adresse
            # d'affichage zoek.officielebekendmakingen.nl/<id>.html refusait la connexion le 16/11/2026 depuis ce poste.
            docs.append({"id": ident, "date": date[:10], "titre": r.findtext(".//dcterms:title", "", NS), "xml": xml,
                         "url": page or r.findtext(".//gzd:preferredUrl", "", NS)
                                or f"https://zoek.officielebekendmakingen.nl/{ident}.html"})
        suivant = racine.findtext("sru:nextRecordPosition", None, NS)
        if not lot or not suivant:
            break
        depart = int(suivant)
    vus, uniques = set(), []
    for d in docs:
        if d["id"] not in vus and debut <= int(d["date"][:4] or 0) <= fin:
            vus.add(d["id"])
            uniques.append(d)
    return sorted(uniques, key=lambda d: (d["date"], d["id"]))


def _nom(naam: ET.Element | None) -> str:
    if naam is None:
        return ""
    prenom, nom = (naam.findtext("voornaam") or "").strip(), (naam.findtext("achternaam") or "").strip()
    if not nom:
        return " ".join("".join(naam.itertext()).split())
    mots = nom.split()   # « Apeldoorn van » : la particule est rangée après le nom
    k = len(mots)
    while k > 1 and mots[k - 1][:1].islower():
        k -= 1
    return " ".join(filter(None, [prenom, *mots[k:], *mots[:k]]))


def _prises_de_parole(xml: str) -> tuple[list[dict], str]:
    """(prises de parole, texte entier). Deux formats : depuis 2011 (<spreekbeurt>) et avant (<spreker><wie>, <voorz>)."""
    racine = ET.fromstring(xml.lstrip("﻿"))
    plat = lambda e: " ".join("".join(e.itertext()).split())
    prises = []
    for e in racine.iter():
        if e.tag == "spreekbeurt":
            s, t = e.find("spreker"), e.find("tekst")
            texte = plat(t if t is not None else e)
            orateur = " ".join(filter(None, [(s.findtext("voorvoegsels") or "").strip() if s is not None else "",
                                             _nom(s.find("naam") if s is not None else None)]))
            parti = (s.findtext("politiek") or "").strip() if s is not None else ""
            # Le tour de parole du président est rangé sous le nom de l'orateur précédent : le texte fait foi.
            m = re.match(r"(De (?:fungerend |waarnemend |tijdelijk )?voorzitter)\s*:", texte, re.I)
            if m:
                orateur, parti = "De voorzitter", ""
            prises.append({"orateur": orateur, "parti": parti, "texte": texte})
        elif e.tag == "spreker" and e.find("wie") is not None:
            w = e.find("wie")
            orateur = " ".join(filter(None, [(w.findtext("aanspr") or "").strip(), plat(w.find("naam")) if w.find("naam") is not None else ""]))
            parti = (w.findtext("partij") or "").strip().strip("()")
            texte = " ".join(plat(k) for k in e if k.tag != "wie")
            prises.append({"orateur": orateur, "parti": parti, "texte": texte})
        elif e.tag == "voorz":
            prises.append({"orateur": "De voorzitter", "parti": "", "texte": plat(e)})
    return prises, plat(racine)


def chercher(expression: str, debut: int = 2000, fin: int = 2026) -> dict:
    """Prises de parole en séance plénière qui contiennent l'expression exacte, par année civile."""
    ans = c.annees(debut, fin)
    par_an = {a: 0 for a in ans}
    if not ans:
        return {"par_an": par_an, "premiere": None, "exemples": [], "limites": "Période vide."}
    motif = c.motif(expression)
    total = int(_sru(_requete(expression, ans[0], ans[-1])).findtext("sru:numberOfRecords", "0", NS))

    if total > MAX_DOCUMENTS:
        for a in ans:
            par_an[a] = int(_sru(_requete(expression, a, a)).findtext("sru:numberOfRecords", "0", NS))
        return {"par_an": par_an, "premiere": None, "exemples": [],
                "limites": (f"Expression trop fréquente ({total} documents) pour relire les débats : le compte est ici un "
                            f"nombre de DOCUMENTS (points d'ordre du jour) donné par le moteur, qui racinise les mots et "
                            f"annonce un compteur estimé ; ni première occurrence ni exemples vérifiés.")}

    occurrences, annexes, sans_xml, hors_parole, faux = [], 0, 0, 0, 0
    for d in _documents(expression, ans[0], ans[-1]):
        if not d["id"].startswith("h-tk-"):   # annexes aux Handelingen (réponses écrites du gouvernement) : pas de la séance
            annexes += 1
            continue
        if not d["xml"]:
            sans_xml += 1
            continue
        prises, entier = _prises_de_parole(c.obtenir("nl", d["xml"], pause=PAUSE))
        trouvees = [(p, m) for p in prises if (m := motif.search(p["texte"]))]
        if not trouvees:
            if m := motif.search(entier):   # dans un titre ou le texte d'une motion, hors de toute prise de parole
                hors_parole += 1
                trouvees = [({"orateur": "", "parti": "", "texte": entier}, m)]
            else:
                faux += 1
        for p, m in trouvees:
            occurrences.append({"date": d["date"], "orateur": p["orateur"], "parti": p["parti"], "url": d["url"],
                                "extrait": c.extrait(p["texte"], m)})
    for o in occurrences:
        par_an[int(o["date"][:4])] += 1
    return {"par_an": par_an,
            "premiere": occurrences[0] if occurrences else None,
            "exemples": occurrences[::-1][:5],
            "limites": (f"Compte des prises de parole en séance plénière de la Tweede Kamer (tours du président et "
                        f"interruptions compris), relues une à une ; {faux} document(s) rendus par le moteur sans "
                        f"l'expression exacte écartés, {hors_parole} compté(s) pour une occurrence hors prise de parole "
                        f"(titre, motion), {sans_xml} sans texte téléchargeable, {annexes} annexe(s) écrite(s) laissée(s) de côté ; les débats de commission "
                        f"(commissiedebatten, wetgevingsoverleggen), publiés ailleurs, et l'Eerste Kamer ne sont pas couverts.")}


def volume(debut: int = 2000, fin: int = 2026) -> dict | None:
    """None : la source ne donne pas le nombre total de prises de parole sans télécharger tous les débats.
    `volume_documents` donne le nombre de documents (points d'ordre du jour) par an, à défaut."""
    return None


def volume_documents(debut: int = 2000, fin: int = 2026) -> dict:
    """Nombre de documents des Handelingen de la Tweede Kamer par an (compteur du moteur, annoncé comme estimé).
    Attention : avant 2011 un document couvre une plage de pages, après 2011 un point d'ordre du jour."""
    return {a: int(_sru(_requete(None, a, a)).findtext("sru:numberOfRecords", "0", NS)) for a in c.annees(debut, fin)}


def extraits(expression, annee: int, combien: int = 120, sigles=None) -> list[dict]:
    """Jusqu'à `combien` prises de parole de l'année civile qui contiennent l'expression exacte, réparties sur toute
    l'année : tous les documents de l'année que le moteur associe à l'expression sont téléchargés et découpés comme
    dans `chercher` (annexes écrites laissées de côté), les prises de parole qui ont l'expression sont relevées dans
    l'ordre des séances, puis on en tire un échantillon régulier. Les occurrences hors de toute prise de parole, que
    `chercher` compte, sont laissées ici : ce sont des listes de pièces reçues et des intitulés de vote. Extrait
    d'environ 600 caractères autour de l'expression ; le lien ouvre le point d'ordre du jour entier.
    `expression` est le nom cherché (ou une liste de formes du nom). `sigles`, en option, est une liste de sigles
    cherchés en plus, en capitales et isolés (voir `x.motif_sigles`) : le moteur est interrogé aussi sur chaque sigle,
    une prise de parole est gardée si elle a le nom ou un sigle, l'extrait est centré sur la première forme rencontrée et chaque
    fiche porte « forme » (« nom », « sigle » ou « les deux »). Sans `sigles`, rien ne change."""
    noms, msig = x.noms(expression), x.motif_sigles(sigles)
    motifs = [c.motif(n) for n in noms]
    debats = {}
    for terme in noms + (list(sigles) if msig else []):
        for d in _documents(terme, annee, annee):
            if d["id"].startswith("h-tk-") and d["xml"]:
                debats.setdefault(d["id"], d)
    debats = sorted(debats.values(), key=lambda d: (d["date"], d["id"]))
    occurrences = []
    for d, xml in x.lire_tous(debats, lambda d: c.obtenir("nl", d["xml"], pause=PAUSE)):
        for p in _prises_de_parole(xml)[0]:
            nom = min((x.portee(m) for mo in motifs if (m := mo.search(p["texte"]))), default=None)
            if o := x.premiere(nom, x.portee(msig.search(p["texte"])) if msig else None):
                occurrences.append((d, p, *o))
    return [x.fiche(d["date"], p["orateur"], p["parti"], d["url"], x.passage(p["texte"], a, b), forme if msig else None)
            for d, p, a, b, forme in x.repartir(occurrences, combien, forme=(lambda t: t[4]) if msig else None)]


if __name__ == "__main__":
    expr = sys.argv[1] if len(sys.argv) > 1 else "mondiale Zuiden"
    d, f = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (2012, 2026)
    print(json.dumps(chercher(expr, d, f), ensure_ascii=False, indent=1))
