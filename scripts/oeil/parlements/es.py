"""Espagne : interventions en séance plénière du Congreso de los Diputados (Diario de Sesiones, Pleno y Diputación Permanente).

Source : le texte intégral de chaque Diario de Sesiones publié par le Congrès (congreso.es, « búsqueda de
publicaciones », affichage « texto íntegro »), sans clé. Le site n'offre pas de recherche plein texte interrogeable
simplement : on télécharge donc une fois le texte de chaque séance plénière depuis la Xe législature (décembre 2011),
on le découpe en prises de parole d'après les en-têtes d'orateur (« El señor PRESIDENTE: », « La señora MINISTRA DE
HACIENDA (Montero Cuadrado): ») et on cherche l'expression exacte dans ce corpus local
(`input/parlements/es/seances/`). Le premier appel est long (un millier de séances), les suivants sont immédiats.

    python scripts/oeil/parlements/es.py "Sur Global" 2012 2026
"""
import gzip
import html
import json
import re
import sys
import time

try:
    from . import _sud as c
    from . import _extraits as x
except ImportError:  # exécution directe du fichier
    import _sud as c
    import _extraits as x

NOM = "Espagne"
CHAMBRE = "Congreso de los Diputados (Pleno y Diputación Permanente)"
LANGUE = "es"
SOURCE = "https://www.congreso.es/es/busqueda-de-publicaciones"

PAUSE = 1.0
# (numéro, chiffres romains, années couvertes, close ?) ; la législature en cours est la dernière.
LEGISLATURES = [(10, "X", 2011, 2016, True), (11, "XI", 2016, 2016, True), (12, "XII", 2016, 2019, True),
                (13, "XIII", 2019, 2019, True), (14, "XIV", 2019, 2023, True), (15, "XV", 2023, 9999, False)]
TROUS = 6             # numéros absents d'affilée avant de conclure qu'une législature est finie
AMORCE = 150          # numéros essayés au plus avant la première séance trouvée d'une législature
FRAICHEUR = 12 * 3600  # secondes avant de regarder de nouveau si la législature en cours a de nouvelles séances

# L'en-tête ouvre une ligne, ou suit une fin de phrase quand le site a collé deux paragraphes sur la même ligne.
_ORATEUR = re.compile(r"(?:^|(?<=[.!?)»…⟧] ))(?:El|La) señora? ([^\n:]{2,160}?):[ \t]*", re.M)
_PAGE = re.compile(r"⟦(\d+)⟧")


def _url(leg: int, romain: str, n: int) -> str:
    return (f"{SOURCE}?p_p_id=publicaciones&p_p_lifecycle=0&p_p_state=normal&p_p_mode=view"
            f"&_publicaciones_mode=mostrarTextoIntegro&_publicaciones_legislatura={romain}"
            f"&_publicaciones_id_texto=(DSCD-{leg}-PL-{n}.CODI.)")


def _est_orateur(nom: str) -> bool:
    """« CASADO BLANCO », « PRESIDENTE DEL GOBIERNO (Sánchez Pérez-Castejón) » : hors parenthèse, des capitales."""
    hors = re.sub(r"\([^)]*\)", "", nom)
    lettres = [ch for ch in hors if ch.isalpha()]
    return len(lettres) >= 2 and sum(ch.isupper() for ch in lettres) / len(lettres) >= 0.8


def _decouper(page: str) -> dict | None:
    """Séance → {"date", "interventions": [[orateur, page, texte], ...]}, ou None si la publication n'existe pas."""
    m = re.search(r'class="datos1">[^<]*?de (\d{2})/(\d{2})/(\d{4})', page)
    if not m:
        return None
    date = f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
    i = page.find('<p class="textoCompleto">')
    corps = page[i:] if i >= 0 else ""
    j = corps.find("</section>")
    corps = corps[:j] if j >= 0 else corps
    corps = re.sub(r"(?is)<script\b.*?</script>", " ", corps)
    corps = re.sub(r"<p style='text-align:center'><a name='\(Página(\d+)\)'>.*?</p>", r" ⟦\1⟧ ", corps)
    corps = re.sub(r"<br\s*/>(?!\s*<br>)", " ", corps)   # retour à la ligne à l'intérieur d'un paragraphe
    corps = re.sub(r"<br\s*/?>", "\n", corps)
    corps = c.nfc(html.unescape(re.sub(r"<[^>]+>", "", corps)))
    corps = re.sub(r"\n\s*(⟦\d+⟧)\s*\n", r" \1 ", corps)   # un saut de page ne coupe pas le paragraphe
    corps = re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n", corps))
    corps = re.sub(r"(?m)^ +", "", corps)
    bornes = [(m.start(), m.end(), c.plat(m.group(1))) for m in _ORATEUR.finditer(corps) if _est_orateur(m.group(1))]
    corps = re.sub(r"[^\S\n]+", " ", corps)   # espaces insécables compris
    bornes = [(m.start(), m.end(), c.plat(m.group(1))) for m in _ORATEUR.finditer(corps) if _est_orateur(m.group(1))]
    interventions = []
    for k, (a, b, orateur) in enumerate(bornes):
        fin = bornes[k + 1][0] if k + 1 < len(bornes) else len(corps)
        pages = _PAGE.findall(corps[:a])
        texte = c.plat(_PAGE.sub(" ", corps[b:fin]))
        if texte:
            interventions.append([orateur, int(pages[-1]) if pages else 1, texte])
    return {"date": date, "interventions": interventions}


def _fichier(cve: str):
    return c.dossier("es", "seances") / f"{cve}.json.gz"


def _synchroniser(journal: bool = False) -> dict:
    """Met à jour le corpus local et rend l'index {"seances": {cve: {date, n}}, "complet": [...], "vu_le": ...}."""
    index = c.lire_json("es", "index.json") or {"seances": {}, "complet": [], "absents": {}, "vu_le": 0}
    for leg, romain, _, _, close in LEGISLATURES:
        if leg in index["complet"] or (not close and time.time() - index["vu_le"] < FRAICHEUR):
            continue
        connus = [int(k.rsplit("-", 1)[1]) for k in index["seances"] if k.startswith(f"DSCD-{leg}-PL-")]
        absents = set(index["absents"].get(str(leg), []))
        n, trous = (max(connus) + 1 if connus and not close else 1), 0
        # Les premiers numéros de la Xe législature n'existent pas en texte intégral : tant qu'aucune séance n'a été
        # trouvée, on avance sans compter les trous (dans la limite de AMORCE numéros).
        while trous < TROUS or (not connus and not any(k.startswith(f"DSCD-{leg}-PL-") for k in index["seances"])
                                and n <= AMORCE):
            cve = f"DSCD-{leg}-PL-{n}"
            if cve in index["seances"]:
                trous = 0
            elif n in absents and close:
                trous += 1
            else:
                page = c.obtenir("es", _url(leg, romain, n), pause=PAUSE, cache=False,
                                 valide=lambda t: 'class="datos1"' in t)
                seance = _decouper(page)
                if seance is None:
                    trous += 1
                    absents.add(n)
                else:
                    trous = 0
                    with gzip.open(_fichier(cve), "wt", encoding="utf-8") as f:
                        json.dump(seance, f, ensure_ascii=False)
                    index["seances"][cve] = {"date": seance["date"], "n": len(seance["interventions"])}
                    if journal:
                        print(cve, seance["date"], len(seance["interventions"]), file=sys.stderr, flush=True)
                if len(index["seances"]) % 20 == 0:
                    index["absents"][str(leg)] = sorted(absents)
                    c.ecrire_json("es", "index.json", index)
            n += 1
        index["absents"][str(leg)] = sorted(absents)
        if close:
            index["complet"].append(leg)
        else:
            index["vu_le"] = time.time()
        c.ecrire_json("es", "index.json", index)
    return index


def _lien(cve: str, page: int) -> str:
    leg = int(cve.split("-")[1])
    romain = next(r for n, r, *_ in LEGISLATURES if n == leg)
    return _url(leg, romain, int(cve.rsplit("-", 1)[1])) + f"#(Página{page})"


def chercher(expression: str, debut: int = 2000, fin: int = 2026) -> dict:
    """Prises de parole en séance plénière du Congrès qui contiennent l'expression exacte, par année civile."""
    ans = c.annees(debut, fin)
    par_an = {a: 0 for a in ans}
    if not ans:
        return {"par_an": par_an, "premiere": None, "exemples": [], "limites": "Période vide."}
    motif = c.motif(expression)
    index = _synchroniser()
    occurrences = []
    seances = sorted((v["date"], k) for k, v in index["seances"].items() if ans[0] <= int(v["date"][:4]) <= ans[-1])
    for date, cve in seances:
        with gzip.open(_fichier(cve), "rt", encoding="utf-8") as f:
            seance = json.load(f)
        for orateur, page, texte in seance["interventions"]:
            if m := motif.search(texte):
                occurrences.append({"date": date, "orateur": orateur, "parti": "", "url": _lien(cve, page),
                                    "extrait": c.extrait(texte, m)})
    for o in occurrences:
        par_an[int(o["date"][:4])] += 1
    dates = [d for d, _ in seances]
    return {"par_an": par_an,
            "premiere": occurrences[0] if occurrences else None,
            "exemples": occurrences[::-1][:5],
            "limites": (f"Compte des prises de parole en séance plénière du Congreso de los Diputados (Pleno et Diputación "
                        f"Permanente, tours de la présidence compris), découpées d'après les en-têtes d'orateur du Diario "
                        f"de Sesiones et relues une à une dans un corpus local de {len(seances)} séance(s) allant du "
                        f"{dates[0] if dates else '-'} au {dates[-1] if dates else '-'} ; le texte intégral n'existe sous "
                        f"cette forme qu'à partir du {min(v['date'] for v in index['seances'].values())} (Xe législature), "
                        f"rien avant ; les commissions et le Sénat ne sont pas comptés ; un "
                        f"titre de point d'ordre du jour placé entre deux orateurs est rattaché à la prise de parole qui le "
                        f"précède ; le Diario n'écrit pas le groupe de l'orateur (parti laissé vide, la fonction figure quand "
                        f"c'est un ministre) ; le lien ouvre le texte intégral de la séance à la page de l'intervention.")}


def volume(debut: int = 2000, fin: int = 2026) -> dict | None:
    """Nombre total de prises de parole par an dans le corpus local (même découpage que `chercher`)."""
    index = _synchroniser()
    total = {a: 0 for a in c.annees(debut, fin)}
    for v in index["seances"].values():
        if int(v["date"][:4]) in total:
            total[int(v["date"][:4])] += v["n"]
    return total


def extraits(expression, annee: int, combien: int = 120, sigles=None) -> list[dict]:
    """Jusqu'à `combien` prises de parole de l'année civile qui contiennent l'expression exacte, réparties sur toute
    l'année : toutes celles du corpus local (mis à jour comme dans `chercher`) sont relevées dans l'ordre des séances,
    puis on en tire un échantillon régulier. Extrait d'environ 600 caractères autour de l'expression ; le Diario
    n'écrit pas le groupe de l'orateur et le lien ouvre la séance à la page de l'intervention.
    `expression` est le nom cherché (ou une liste de formes du nom). `sigles`, en option, est une liste de sigles
    cherchés en plus, en capitales et isolés (voir `x.motif_sigles`) : une prise de parole est alors gardée si elle a le nom ou
    un sigle, l'extrait est centré sur la première forme rencontrée, et chaque fiche porte « forme » (« nom »,
    « sigle » ou « les deux »). Sans `sigles`, rien ne change."""
    motifs, msig = [c.motif(n) for n in x.noms(expression)], x.motif_sigles(sigles)
    try:
        index = _synchroniser()
    except c.SourceIndisponible as e:   # site fermé ou en panne : on lit le corpus déjà sur le disque, sans mise à jour
        index = c.lire_json("es", "index.json")
        if not index or not index.get("seances"):
            raise
        print(f"es {annee} : mise à jour du corpus impossible ({str(e)[:120]}), lecture du corpus local tel quel",
              file=sys.stderr, flush=True)
    seances = sorted((v["date"], k) for k, v in index["seances"].items() if int(v["date"][:4]) == annee)
    occurrences = []
    for date, cve in seances:
        with gzip.open(_fichier(cve), "rt", encoding="utf-8") as f:
            seance = json.load(f)
        for orateur, page, texte in seance["interventions"]:
            nom = min((x.portee(m) for mo in motifs if (m := mo.search(texte))), default=None)
            if r := x.premiere(nom, x.portee(msig.search(texte)) if msig else None):
                occurrences.append((date, orateur, _lien(cve, page), texte, *r))
    return [x.fiche(date, orateur, "", lien, x.passage(texte, a, b), forme if msig else None)
            for date, orateur, lien, texte, a, b, forme in x.repartir(occurrences, combien, forme=(lambda t: t[6]) if msig else None)]


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--synchroniser":
        i = _synchroniser(journal=True)
        print(len(i["seances"]), "séances dans le corpus")
        sys.exit(0)
    expr = sys.argv[1] if len(sys.argv) > 1 else "Sur Global"
    d, f = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (2012, 2026)
    print(json.dumps(chercher(expr, d, f), ensure_ascii=False, indent=1))
