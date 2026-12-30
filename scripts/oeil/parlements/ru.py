"""Russie : interventions en séance plénière de la Douma d'État (sténogrammes).

Source : la base publique « Стенограммы заседаний Государственной Думы » (transcript.duma.gov.ru), sans clé.
L'API api.duma.gov.ru exige une inscription : elle n'est pas utilisée. Le moteur de recherche de la base ne sait pas
chercher une phrase (il rend toute séance où les mots apparaissent, même séparés) : il ne sert ici qu'à lister les
sténogrammes d'une année. Chaque sténogramme est téléchargé une fois, découpé en prises de parole et rangé dans
`input/parlements/ru/seances/` ; l'expression est ensuite cherchée localement, déclinaisons comprises.

Déclinaisons : chaque mot de plus de trois lettres est ramené à son radical (terminaison de cas retirée) et retrouvé
avec n'importe quelle terminaison de nom ou d'adjectif ; « Глобальный Юг » trouve donc « Глобального Юга »,
« Глобальному Югу », « Глобальным Югом »... Les sigles en capitales (ООН) restent exacts ; ё et е sont confondus.

    python scripts/oeil/parlements/ru.py "Глобальный Юг" 2012 2026

Premier passage : environ 70 sténogrammes par an à télécharger (une requête par seconde), puis tout est local.
"""
import json
import re
import sys

try:
    from . import _eurasie as c
    from . import _extraits as x
except ImportError:  # exécution directe du fichier
    import _eurasie as c
    import _extraits as x

NOM = "Russie"
CHAMBRE = "Douma d'État"
LANGUE = "ru"
SOURCE = "http://transcript.duma.gov.ru/"

RECHERCHE = SOURCE + "search/"
PAUSE = 1.0
PAR_PAGE = 30
MOIS = {"января": 1, "февраля": 2, "марта": 3, "апреля": 4, "мая": 5, "июня": 6, "июля": 7, "августа": 8,
        "сентября": 9, "октября": 10, "ноября": 11, "декабря": 12}
# Terminaisons de cas des noms et des adjectifs (е vaut ё), de la plus longue à la plus courte.
TERMINAISONS = sorted({"ый", "ий", "ой", "ая", "яя", "ое", "ее", "ые", "ие", "ого", "его", "ому", "ему", "ым", "им",
                       "ом", "ем", "ых", "их", "ую", "юю", "ыми", "ими", "ей", "а", "я", "о", "е", "ы", "и", "у", "ю",
                       "ь", "й", "ам", "ям", "ах", "ях", "ами", "ями", "ов", "ев", "ия", "ии", "ию", "ией", "ием",
                       "иям", "иях", "иями", "ью"}, key=lambda t: (-len(t), t))


def _plie(texte: str) -> str:
    """Minuscules et ё -> е, sans changer la longueur (les positions restent valables dans le texte d'origine)."""
    p = texte.lower().replace("ё", "е")
    return p if len(p) == len(texte) else "".join((ch.lower() if len(ch.lower()) == 1 else ch) for ch in texte).replace("ё", "е")


def _radical(mot: str) -> str | None:
    """Radical d'un mot plié, ou None s'il ne se décline pas ici (mot court, sigle, mot non cyrillique)."""
    if len(mot) <= 3 or not re.fullmatch(r"[а-я]+", mot):
        return None
    for t in TERMINAISONS:
        if mot.endswith(t) and len(mot) - len(t) >= 3:
            return mot[: -len(t)]
    return mot


def formes(expression: str, declinaisons: bool = True) -> str:
    """Le motif (expression régulière sur texte plié) qui sert à la recherche : à lire pour savoir ce qui est compté."""
    fin = "(?:" + "|".join(TERMINAISONS) + ")?"
    morceaux = []
    for brut in c.mots(expression):
        brut = brut.strip(",.;:«»\"")        # « порядок, » : la virgule collée au mot empêchait de le décliner
        if not brut:
            continue
        mot = _plie(brut)
        if not declinaisons or (brut.isupper() and len(brut) > 1):
            morceaux.append(re.escape(mot))                       # sigle ou recherche stricte : forme exacte
        elif len(mot) <= 3 and re.fullmatch(r"[а-я]+", mot):
            morceaux.append(re.escape(mot) + fin)                 # mot court (юг, мир) : la forme + une terminaison
        else:
            r = _radical(mot)
            if r == mot and len(mot) > 4 and mot.endswith(("ок", "ек")):
                # voyelle mobile : порядок, порядка, порядке (le radical perd sa voyelle aux cas obliques)
                morceaux.append(re.escape(mot[:-2]) + "(?:" + mot[-2:] + "|к" + fin[:-1] + ")")
            else:
                morceaux.append(re.escape(r) + fin if r is not None else re.escape(mot))
    return r"(?<!\w)" + r"[\s,‐‑‒–—―\-]+".join(morceaux) + r"(?!\w)"


def _liste(an: int) -> list[dict]:
    """Les sténogrammes d'une année : [{id, date, url}], du plus ancien au plus récent."""
    jours = 1 if an >= c.annee_courante() else None    # l'année en cours bouge : liste relue chaque jour
    seances, page = [], 1
    while True:
        h = c.obtenir("ru", RECHERCHE, {"by": "date", "sessid": 0, "doctype": 3, "dt_start": f"01.01.{an}",
                                         "dt_end": f"31.12.{an}", "phrase1": "", "PAGEN_1": page}, pause=PAUSE, jours=jours)
        lot = re.findall(r'<a href="/node/(\d+)/">\s*([^<]+)</a>', h)
        for ident, titre in lot:
            m = re.search(r"(\d{1,2})\s+([а-яё]+)\s+(\d{4})", titre.lower())
            if m and m.group(2) in MOIS and int(m.group(3)) == an:
                seances.append({"id": ident, "date": f"{an}-{MOIS[m.group(2)]:02d}-{int(m.group(1)):02d}",
                                "url": f"{SOURCE}node/{ident}/"})
        total = re.search(r"из\s+(\d+)", h)
        if len(lot) < PAR_PAGE or (total and page * PAR_PAGE >= int(total.group(1))) or page > 40:
            break
        page += 1
    vus, uniques = set(), []
    for s in seances:
        if s["id"] not in vus:
            vus.add(s["id"])
            uniques.append(s)
    return sorted(uniques, key=lambda s: (s["date"], int(s["id"])))


def _decouper(html: str) -> list[dict]:
    """Prises de parole d'un sténogramme. Une prise commence au paragraphe qui s'ouvre sur un nom en gras
    (« Председательствующий. », « Иванов И. И., фракция ... ») ; les résultats de vote (blocs à part) sont retirés."""
    i = html.find('id="selectable-content"')
    corps = html[html.find(">", i) + 1:] if i >= 0 else html
    corps = re.sub(r"<(blockquote|h3)\b.*?</\1>", " ", corps, flags=re.S)
    prises, courante = [], None
    for p in re.findall(r"<p\b[^>]*>(.*?)</p>", corps, flags=re.S):
        m = re.match(r"\s*<b>(.*?)</b>(.*)", p, flags=re.S)
        nom = c.sans_balises(m.group(1)).rstrip(" ,.:") if m else ""
        if m and 1 < len(nom) < 90:
            reste, role = m.group(2), ""
            r = re.match(r"\s*<i>(.*?)</i>(.*)", reste, flags=re.S)
            if r:
                role, reste = c.sans_balises(r.group(1)).strip(" ."), r.group(2)
            f = re.search(r"фракция\s+(.+)$", role)
            parti = f.group(1).strip(' ."«»') if f else ""
            fonction = role[: f.start()].strip(" ,") if f else role
            courante = {"orateur": nom + (f" ({fonction})" if fonction else ""), "parti": parti, "textes": [c.sans_balises(reste)]}
            prises.append(courante)
        elif courante is not None:
            courante["textes"].append(c.sans_balises(p))
    return [{"orateur": x["orateur"], "parti": x["parti"], "texte": c.plat(" ".join(x["textes"]))} for x in prises]


def _seance(s: dict) -> list[dict]:
    fichier = c.dossier("ru") / "seances" / f"{s['id']}.json.gz"
    if c.frais(fichier, None):
        return c.lire(fichier)["prises"]
    prises = _decouper(c.obtenir("ru", s["url"], pause=PAUSE, cache=False))
    if not prises:                     # sténogramme illisible (mise en page à part) : noté et sauté, il ne bloque pas toute la recherche
        print(f"ru : aucune prise de parole reconnue dans {s['url']}, séance sautée", flush=True)
        c.ecrire(fichier, {**s, "prises": [], "illisible": True})
        return []
    c.ecrire(fichier, {**s, "prises": prises})
    return prises


def _completer(prises: list[dict]) -> list[dict]:
    """La fonction et la fraction ne sont imprimées qu'à la première prise de parole d'un orateur dans la séance :
    on les reporte sur ses prises suivantes (« Пушков А. К. » sans mention = le même que plus haut)."""
    connus, sortie = {}, []
    for p in prises:
        nom = p["orateur"].split(" (")[0]
        nom += "." if re.search(r" [А-ЯЁ]$", nom) else ""
        orateur = nom + p["orateur"][len(p["orateur"].split(" (")[0]):]
        if p["parti"] or " (" in p["orateur"]:
            connus[nom] = (orateur, p["parti"])
        elif nom in connus:
            orateur, parti = connus[nom]
            sortie.append({**p, "orateur": orateur, "parti": parti})
            continue
        sortie.append({**p, "orateur": orateur})
    return sortie


def _corpus(debut: int, fin: int):
    """Itère (séance, prises de parole) dans l'ordre chronologique ; télécharge ce qui manque."""
    for an in c.annees(debut, fin):
        seances = _liste(an)
        manquantes = sum(1 for s in seances if not (c.dossier("ru") / "seances" / f"{s['id']}.json.gz").exists())
        if manquantes:
            c.suivi(f"ru {an} : {manquantes} sténogramme(s) à télécharger sur {len(seances)}")
        for s in seances:
            yield s, _completer(_seance(s))


def chercher(expression: str, debut: int = 2000, fin: int = 2026, declinaisons: bool = True) -> dict:
    """Prises de parole en séance plénière qui contiennent l'expression (toutes déclinaisons par défaut), par année."""
    ans = c.annees(debut, fin)
    par_an = {a: 0 for a in ans}
    motif = re.compile(formes(expression, declinaisons))
    occurrences, seances, vues = [], 0, {}
    for s, prises in _corpus(debut, fin):
        seances += 1
        for p in prises:
            m = motif.search(_plie(p["texte"]))
            if m:
                forme = c.plat(p["texte"][m.start():m.end()]).lower()
                vues[forme] = vues.get(forme, 0) + 1
                occurrences.append({"date": s["date"], "orateur": p["orateur"], "parti": p["parti"], "url": s["url"],
                                    "extrait": c.extrait(p["texte"], m.start(), m.end())})
    for o in occurrences:
        par_an[int(o["date"][:4])] += 1
    principales = ", ".join(f"« {f} » {n}" for f, n in sorted(vues.items(), key=lambda x: -x[1])[:6])
    return {"par_an": par_an,
            "premiere": occurrences[0] if occurrences else None,
            "exemples": occurrences[::-1][:5],
            "limites": (f"Compte des prises de parole en séance plénière de la Douma d'État (tours du président de séance "
                        f"et répliques « Из зала » compris) dans {seances} sténogrammes relus en entier ; "
                        + ("toutes les formes déclinées sont comptées" if declinaisons else "forme exacte seulement")
                        + (f" (premières formes trouvées : {principales})" if principales else "")
                        + " ; le lien mène au sténogramme de la séance entière, pas à l'intervention ; les commissions, "
                          "les auditions parlementaires, le Conseil de la Fédération et les passages « не для опубликования » "
                          "ne sont pas couverts ; un sigle (ООН) se cherche à part.")}


def volume(debut: int = 2000, fin: int = 2026) -> dict | None:
    """Nombre total de prises de parole par an, compté sur les sténogrammes locaux (les télécharge s'ils manquent).
    Une prise de parole du président de séance (« Спасибо. ») compte comme une autre."""
    par_an = {a: 0 for a in c.annees(debut, fin)}
    for s, prises in _corpus(debut, fin):
        par_an[int(s["date"][:4])] += len(prises)
    return par_an


def extraits(expression: str, annee: int, combien: int = 120) -> list[dict]:
    """Jusqu'à `combien` prises de parole de l'année civile qui contiennent l'expression (toutes déclinaisons, comme
    dans `chercher`), réparties sur toute l'année : toutes celles des sténogrammes de l'année sont relevées dans
    l'ordre des séances, puis on en tire un échantillon régulier. Extrait d'environ 600 caractères autour de
    l'expression ; le lien mène au sténogramme de la séance entière."""
    motif = re.compile(formes(expression))
    occurrences = []
    for s, prises in _corpus(annee, annee):
        for p in prises:
            if m := motif.search(_plie(p["texte"])):
                occurrences.append((s, p, m.start(), m.end()))
    return [x.fiche(s["date"], p["orateur"], p["parti"], s["url"], x.passage(p["texte"], a, b))
            for s, p, a, b in x.repartir(occurrences, combien)]


if __name__ == "__main__":
    expr = sys.argv[1] if len(sys.argv) > 1 else "Глобальный Юг"
    d, f = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (2012, 2026)
    print(json.dumps(chercher(expr, d, f), ensure_ascii=False, indent=1))
