"""Chili : interventions en séance plénière de la Chambre des députés et du Sénat (Diario de Sesiones).

Source : les données ouvertes de la Biblioteca del Congreso Nacional (BCN), point d'accès SPARQL public
https://datos.bcn.cl/sparql, sans clé. Chaque « Participación » de type « Intervención » rattachée à un Diario de
Sesión porte son texte, sa date, sa chambre et son orateur. La recherche plein texte du serveur (bif:contains)
présélectionne les interventions ; l'expression exacte est ensuite vérifiée ici, sur le texte reçu.

    python scripts/oeil/parlements/cl.py "Sur Global" 2012 2026
"""
import csv
import io
import json
import re
import sys

try:
    from . import _sud as c
    from . import _extraits as x
except ImportError:  # exécution directe du fichier
    import _sud as c
    import _extraits as x

NOM = "Chili"
CHAMBRE = "Cámara de Diputadas y Diputados et Senado"
LANGUE = "es"
SOURCE = "https://datos.bcn.cl/"

SPARQL = "https://datos.bcn.cl/sparql"
PAUSE = 1.5
LOT = 40    # interventions dont on demande le texte par requête
PREFIXES = ("PREFIX r: <http://datos.bcn.cl/ontologies/bcn-resources#> "
            "PREFIX b: <http://datos.bcn.cl/ontologies/bcn-biographies#> "
            "PREFIX dc: <http://purl.org/dc/elements/1.1/> PREFIX foaf: <http://xmlns.com/foaf/0.1/> "
            "PREFIX xsd: <http://www.w3.org/2001/XMLSchema#> ")
_CHAMBRES = {"camara-de-diputados": "Cámara", "senado": "Senado"}
csv.field_size_limit(10 ** 9)


def _sparql(requete: str) -> list[dict]:
    brut = c.obtenir("cl", SPARQL, {"query": PREFIXES + requete, "format": "text/csv"}, pause=PAUSE, delai=300,
                     valide=lambda t: not t.lstrip().startswith("Virtuoso"))
    return list(csv.DictReader(io.StringIO(brut)))


def _phrase(expression: str) -> str:
    """Argument de bif:contains : la phrase entre guillemets, sans caractère qui casserait la requête."""
    mots = re.findall(r"\w+", c.nfc(expression))
    if not mots:
        raise ValueError("expression vide")
    return "'\"" + " ".join(mots) + "\"'"


def _interventions(expression: str, debut: int, fin: int) -> list[dict]:
    """Interventions que le moteur plein texte associe à l'expression, avec leur texte. Deux temps, parce qu'un
    filtre de date dans la requête plein texte la rend très lente : d'abord la liste complète (sans texte, une
    seule requête), puis le texte des seules interventions de la période, par paquets."""
    lignes = _sparql(
        "SELECT ?s ?f ?org ?e ?nom WHERE { ?s r:tieneTipoParticipacion r:Intervencion ; rdf:value ?v ; r:esParteDe ?d . "
        f"?v bif:contains {_phrase(expression)} . ?d a r:DiarioDeSesion ; dc:date ?f ; r:tieneAutor ?org . "
        "OPTIONAL { ?s r:tieneEmisor ?e . OPTIONAL { ?e foaf:name ?nom } } }")
    uniques = {}
    for x in lignes:   # une intervention à plusieurs émetteurs revient plusieurs fois : on garde la première
        if debut <= int(x["f"][:4]) <= fin:
            uniques.setdefault(x["s"], x)
    retenues = sorted(uniques.values(), key=lambda x: (x["f"], x["s"]))
    for k in range(0, len(retenues), LOT):
        paquet = retenues[k:k + LOT]
        textes = _sparql("SELECT ?s ?v WHERE { VALUES ?s { " + " ".join(f"<{x['s']}>" for x in paquet)
                         + " } ?s rdf:value ?v }")
        par_id = {}
        for t in textes:   # plusieurs valeurs possibles pour une même section : on les met bout à bout
            par_id[t["s"]] = (par_id.get(t["s"], "") + " " + t["v"]).strip()
        for x in paquet:
            x["v"] = par_id.get(x["s"], "")
    return retenues


def _parti(personne: str, date: str) -> str:
    """Parti de l'orateur à la date de la séance, d'après ses militances enregistrées par la BCN ("" si inconnu)."""
    if not personne:
        return ""
    try:
        lignes = _sparql(f"SELECT ?pp ?p ?deb ?fin WHERE {{ <{personne}> b:hasMilitancy ?m . ?m b:hasPoliticalParty ?pp . "
                         "OPTIONAL { ?pp rdfs:label ?p } OPTIONAL { ?m b:hasBeginning ?x . ?x b:originalDate ?deb } "
                         "OPTIONAL { ?m b:hasEnd ?y . ?y b:originalDate ?fin } }")
    except c.SourceIndisponible:
        return ""
    bons = [x for x in lignes if (x["deb"] or "0000")[:10] <= date and date <= (x["fin"] or "9999")[:10]]
    bons.sort(key=lambda x: x["deb"] or "", reverse=True)
    if not bons:
        return ""
    # certains partis récents n'ont pas de libellé : on lit alors le nom dans leur identifiant
    return bons[0]["p"] or bons[0]["pp"].rsplit("/", 1)[-1].replace("-", " ").capitalize()


_ENTETE = re.compile(r"^\s*(?:El|La)\s+(?:señor(?:a|ita)?|diputad[oa]|senador[a]?|ministr[oa]|president[ea])\s+([^.]{2,90}?)\s*\.\s*[-–—]")


def _fiche(x: dict, m: re.Match, texte: str) -> dict:
    orateur = x["nom"].strip()
    if not orateur and (e := _ENTETE.match(texte)):
        orateur = e.group(1).strip()
    chambre = _CHAMBRES.get(x["org"].rsplit("/", 1)[-1], "")
    return {"date": x["f"][:10],
            "orateur": f"{orateur} ({chambre})" if orateur and chambre else orateur or chambre,
            "parti": "", "_personne": x["e"],
            "url": x["s"].replace("http://", "https://", 1), "extrait": c.extrait(texte, m)}


def chercher(expression: str, debut: int = 2000, fin: int = 2026) -> dict:
    """Interventions en séance plénière (Chambre et Sénat) qui contiennent l'expression exacte, par année civile."""
    ans = c.annees(debut, fin)
    par_an = {a: 0 for a in ans}
    if not ans:
        return {"par_an": par_an, "premiere": None, "exemples": [], "limites": "Période vide."}
    motif = c.motif(expression)
    occurrences, faux = [], 0
    for x in _interventions(expression, ans[0], ans[-1]):
        texte = c.plat(x["v"])
        if m := motif.search(texte):
            occurrences.append(_fiche(x, m, texte))
        else:
            faux += 1
    occurrences.sort(key=lambda o: (o["date"], o["url"]))
    for o in occurrences:
        par_an[int(o["date"][:4])] += 1
    choisies = ([occurrences[0]] if occurrences else []) + occurrences[::-1][:5]
    for o in choisies:   # le parti n'est cherché que pour les occurrences montrées
        if "_personne" in o:
            o["parti"] = _parti(o["_personne"], o["date"])
    for o in occurrences:
        o.pop("_personne", None)
    return {"par_an": par_an,
            "premiere": occurrences[0] if occurrences else None,
            "exemples": occurrences[::-1][:5],
            "limites": (f"Compte des interventions en séance plénière de la Chambre des députés et du Sénat du Chili, "
                        f"telles que la Biblioteca del Congreso Nacional les a découpées dans les Diarios de Sesiones "
                        f"(une intervention peut inclure la phrase du président qui donne la parole) ; présélection par "
                        f"le moteur plein texte de la BCN puis expression exacte vérifiée sur chaque texte ({faux} "
                        f"intervention(s) rendue(s) par le moteur sans l'expression exacte écartée(s)) ; les deux chambres "
                        f"sont additionnées, la chambre est indiquée après le nom de l'orateur ; ne sont pas comptés les "
                        f"commissions, les textes de motions, rapports et documents annexés aux séances, ni une forme "
                        f"coupée autrement que par un espace que le moteur n'aurait pas reconnue ; les séances des "
                        f"dernières semaines peuvent ne pas être encore versées, et le parti (militance connue de la BCN "
                        f"à la date de la séance) n'est renseigné que pour la première occurrence et les exemples.")}


def volume(debut: int = 2000, fin: int = 2026) -> dict | None:
    """Nombre total d'interventions en séance plénière (Chambre et Sénat) par an, même définition que `chercher`."""
    ans = c.annees(debut, fin)
    if not ans:
        return {}
    lignes = _sparql(
        "SELECT ?a (COUNT(DISTINCT ?s) AS ?n) WHERE { ?s r:tieneTipoParticipacion r:Intervencion ; r:esParteDe ?d . "
        "?d a r:DiarioDeSesion ; dc:date ?f . "
        f'FILTER(?f >= "{ans[0]}-01-01"^^xsd:date && ?f <= "{ans[-1]}-12-31"^^xsd:date) '
        "BIND(SUBSTR(STR(?f), 1, 4) AS ?a) } GROUP BY ?a")
    lus = {int(x["a"]): int(x["n"]) for x in lignes}
    return {a: lus.get(a, 0) for a in ans}


def extraits(expression, annee: int, combien: int = 120, sigles=None) -> list[dict]:
    """Jusqu'à `combien` interventions de l'année civile (Chambre et Sénat) qui contiennent l'expression exacte,
    réparties sur toute l'année : toutes celles que le moteur de la BCN associe à l'expression sont relues comme dans
    `chercher` et triées par date, puis on en tire un échantillon régulier. Le parti (militance connue de la BCN à la
    date de la séance) est cherché pour chaque extrait rendu. Extrait d'environ 600 caractères autour de l'expression.
    `expression` est le nom cherché (ou une liste de formes du nom). `sigles`, en option, est une liste de sigles
    cherchés en plus, en capitales et isolés (voir `x.motif_sigles`) : le moteur est interrogé aussi sur chaque sigle,
    une intervention est gardée si elle a le nom ou un sigle, l'extrait est centré sur la première forme rencontrée et chaque
    fiche porte « forme » (« nom », « sigle » ou « les deux »). Sans `sigles`, rien ne change."""
    if annee not in c.annees(annee, annee):
        return []
    noms, msig = x.noms(expression), x.motif_sigles(sigles)
    motifs = [c.motif(n) for n in noms]
    interventions = {}
    for terme in noms + (list(sigles) if msig else []):
        for inter in _interventions(terme, annee, annee):
            interventions.setdefault(inter["s"], inter)
    occurrences = []
    for inter in interventions.values():
        texte = c.plat(inter["v"])
        nom = min((x.portee(m) for mo in motifs if (m := mo.search(texte))), default=None)
        if o := x.premiere(nom, x.portee(msig.search(texte)) if msig else None):
            occurrences.append((inter, texte, *o))
    occurrences.sort(key=lambda o: (o[0]["f"][:10], o[0]["s"]))
    sortie = []
    for inter, texte, a, b, forme in x.repartir(occurrences, combien, forme=(lambda t: t[4]) if msig else None):
        # `_fiche` donne l'orateur, la chambre et le lien ; elle ne se sert de l'occurrence que pour son propre
        # extrait court, refait ici en large : on lui passe le premier caractère de la forme trouvée.
        f = _fiche(inter, re.compile(".", re.S).match(texte, a), texte)
        sortie.append(x.fiche(f["date"], f["orateur"], _parti(f["_personne"], f["date"]), f["url"],
                              x.passage(texte, a, b), forme if msig else None))
    return sortie


if __name__ == "__main__":
    expr = sys.argv[1] if len(sys.argv) > 1 else "Sur Global"
    d, f = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (2012, 2026)
    print(json.dumps(chercher(expr, d, f), ensure_ascii=False, indent=1))
