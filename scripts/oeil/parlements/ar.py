"""Argentine : prises de parole en séance du Sénat de la Nation (versiones taquigráficas).

Attention : c'est le SÉNAT, pas la Chambre des députés. Le site de la Cámara de Diputados (hcdn.gob.ar,
diputados.gob.ar) ne répondait pas depuis ce poste le 16/11/2026 (délai de connexion dépassé), alors que le Sénat
publie librement la version sténographique de chaque séance en PDF (senado.gob.ar, « Versiones taquigráficas », sans
clé). Le site n'a pas de recherche plein texte : on télécharge une fois le PDF des séances des années demandées, on en
extrait le texte, on le découpe en prises de parole d'après les en-têtes d'orateur (« Sr. Mayans.- », « Sr. Presidente
(Abdala).- ») et on cherche l'expression exacte dans ce corpus local (`input/parlements/ar/seances/`).

    python scripts/oeil/parlements/ar.py "Sur Global" 2012 2026
"""
import gzip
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

NOM = "Argentine"
CHAMBRE = "Senado de la Nación"
LANGUE = "es"
SOURCE = "https://www.senado.gob.ar/parlamentario/sesiones/busquedaTac"

BASE = "https://www.senado.gob.ar"
PAUSE = 1.5
PREMIERE_ANNEE = 1998   # première année pleine de la liste du Sénat
FRAICHEUR = 12 * 3600

_LIGNE = re.compile(r'href="(/parlamentario/sesiones/(\d\d)-(\d\d)-(\d{4})/(\d+)/downloadTac)"')
_ORATEUR = re.compile(r"^[ \t]*(Sra?\. [^\n.:;]{2,80}?)\.[ \t]*[-–—]+[ \t]*", re.M)
_ENTETE_PAGE = re.compile(r"\A(?:[^\n]*\n){0,8}?[ \t]*Dirección General de Taquígrafos[ \t]*\n(?:[ \t]*Pág\. \d+[ \t]*\n)?")
_PAGE = re.compile(r"⟦(\d+)⟧")


def _catalogue(index: dict) -> None:
    if index["documents"] and time.time() - index["vu_le"] < FRAICHEUR:
        return
    t = c.obtenir("ar", SOURCE, pause=PAUSE, delai=240, cache=False, valide=lambda x: "downloadTac" in x)
    for chemin, j, m, a, _ in _LIGNE.findall(t):
        index["documents"].setdefault(BASE + chemin, f"{a}-{m}-{j}")
    index["vu_le"] = time.time()
    c.ecrire_json("ar", "index.json", index)


def _decouper(pages: list[str]) -> list[list]:
    """Pages d'une version sténographique → [[orateur, page, texte], ...]."""
    corps = "\n".join(f" ⟦{k}⟧ \n" + _ENTETE_PAGE.sub("", c.nfc(p)) for k, p in enumerate(pages, 1))
    bornes = [(m.start(), m.end(), c.plat(m.group(1))) for m in _ORATEUR.finditer(corps)]
    prises = []
    for k, (a, b, orateur) in enumerate(bornes):
        fin = bornes[k + 1][0] if k + 1 < len(bornes) else len(corps)
        vues = _PAGE.findall(corps[:a])
        texte = c.plat(_PAGE.sub(" ", corps[b:fin]))
        if texte:
            prises.append([orateur, int(vues[-1]) if vues else 1, texte])
    return prises


def _fichier(url: str):
    m = _LIGNE.search('href="' + url.replace(BASE, "") + '"')
    return c.dossier("ar", "seances") / f"{m.group(4)}-{m.group(3)}-{m.group(2)}_{m.group(5)}.json.gz"


def _synchroniser(debut: int, fin: int, journal: bool = False) -> dict:
    """Met à jour le corpus local pour les années [debut, fin] et rend l'index."""
    index = c.lire_json("ar", "index.json") or {"documents": {}, "seances": {}, "echecs": {}, "vu_le": 0}
    _catalogue(index)
    a_faire = sorted((u for u, d in index["documents"].items()
                      if debut <= int(d[:4]) <= fin and u not in index["seances"] and u not in index["echecs"]),
                     key=lambda u: index["documents"][u], reverse=True)
    for k, url in enumerate(a_faire, 1):
        try:
            pages = c.pages_pdf("ar", url, pause=PAUSE, garder_pdf=False)
        except c.SourceIndisponible as e:
            index["echecs"][url] = str(e)[:300]
            continue
        if len("".join(pages).strip()) < 500:
            index["echecs"][url] = "PDF sans couche texte (numérisé) ou vide"
            continue
        prises = _decouper(pages)
        with gzip.open(_fichier(url), "wt", encoding="utf-8") as f:
            json.dump({"url": url, "date": index["documents"][url], "prises": prises}, f, ensure_ascii=False)
        index["seances"][url] = {"date": index["documents"][url], "n": len(prises), "pages": len(pages)}
        if journal:
            print(f"{k}/{len(a_faire)} {index['documents'][url]} {len(prises)} prises, {len(pages)} p.", file=sys.stderr, flush=True)
        if k % 20 == 0:
            c.ecrire_json("ar", "index.json", index)
    c.ecrire_json("ar", "index.json", index)
    return index


def chercher(expression: str, debut: int = 2000, fin: int = 2026) -> dict:
    """Prises de parole en séance du Sénat qui contiennent l'expression exacte, par année civile."""
    ans = c.annees(debut, fin)
    par_an = {a: 0 for a in ans}
    if not ans:
        return {"par_an": par_an, "premiere": None, "exemples": [], "limites": "Période vide."}
    motif = c.motif(expression)
    index = _synchroniser(ans[0], ans[-1])
    occurrences = []
    seances = sorted((v["date"], u) for u, v in index["seances"].items() if ans[0] <= int(v["date"][:4]) <= ans[-1])
    for date, url in seances:
        with gzip.open(_fichier(url), "rt", encoding="utf-8") as f:
            seance = json.load(f)
        for orateur, page, texte in seance["prises"]:
            if m := motif.search(texte):
                occurrences.append({"date": date, "orateur": orateur, "parti": "", "url": f"{url}#page={page}",
                                    "extrait": c.extrait(texte, m)})
    for o in occurrences:
        par_an[int(o["date"][:4])] += 1
    echecs = sum(1 for u in index["echecs"] if ans[0] <= int(index["documents"][u][:4]) <= ans[-1])
    return {"par_an": par_an,
            "premiere": occurrences[0] if occurrences else None,
            "exemples": occurrences[::-1][:5],
            "limites": (f"Compte des prises de parole en séance du SÉNAT argentin (la Chambre des députés n'est pas couverte : "
                        f"son site ne répondait pas), découpées automatiquement d'après les en-têtes d'orateur dans le texte "
                        f"extrait des PDF des versions sténographiques et relues une à une ; corpus local de {len(seances)} "
                        f"séance(s) sur la période, {echecs} PDF illisible(s) ou numérisé(s) écarté(s) ; le Sénat siège peu "
                        f"(12 à 32 séances par an), les chiffres sont donc petits par construction ; la liste du Sénat "
                        f"commence en {PREMIERE_ANNEE} ; les commissions et les textes insérés en annexe ne sont pas comptés "
                        f"à part (une insertion en fin de séance est rattachée au dernier orateur) ; la version sténographique "
                        f"n'écrit ni le parti ni le prénom de l'orateur ; le lien télécharge le PDF de la séance (page indiquée).")}


def volume(debut: int = 2000, fin: int = 2026) -> dict | None:
    """Nombre total de prises de parole par an dans le corpus local (même découpage que `chercher`)."""
    ans = c.annees(debut, fin)
    if not ans:
        return {}
    index = _synchroniser(ans[0], ans[-1])
    total = {a: 0 for a in ans}
    for v in index["seances"].values():
        if int(v["date"][:4]) in total:
            total[int(v["date"][:4])] += v["n"]
    return total


def extraits(expression, annee: int, combien: int = 120, sigles=None) -> list[dict]:
    """Jusqu'à `combien` prises de parole de l'année civile qui contiennent l'expression exacte, réparties sur toute
    l'année : toutes celles du corpus local du Sénat (mis à jour comme dans `chercher`) sont relevées dans l'ordre des
    séances, puis on en tire un échantillon régulier. Extrait d'environ 600 caractères autour de l'expression ; la
    version sténographique n'écrit pas le parti et le lien télécharge le PDF de la séance (page indiquée).
    `expression` est le nom cherché (ou une liste de formes du nom). `sigles`, en option, est une liste de sigles
    cherchés en plus, en capitales et isolés (voir `x.motif_sigles`) : une prise de parole est alors gardée si elle a le nom ou
    un sigle, l'extrait est centré sur la première forme rencontrée, et chaque fiche porte « forme » (« nom »,
    « sigle » ou « les deux »). Sans `sigles`, rien ne change."""
    if annee not in c.annees(annee, annee):
        return []
    motifs, msig = [c.motif(n) for n in x.noms(expression)], x.motif_sigles(sigles)
    try:
        index = _synchroniser(annee, annee)
    except c.SourceIndisponible as e:   # site fermé ou en panne : on lit le corpus déjà sur le disque, sans mise à jour
        index = c.lire_json("ar", "index.json")
        if not index or not index.get("seances"):
            raise
        print(f"ar {annee} : mise à jour du corpus impossible ({str(e)[:120]}), lecture du corpus local tel quel",
              file=sys.stderr, flush=True)
    seances = sorted((v["date"], u) for u, v in index["seances"].items() if int(v["date"][:4]) == annee)
    occurrences = []
    for date, url in seances:
        with gzip.open(_fichier(url), "rt", encoding="utf-8") as f:
            seance = json.load(f)
        for orateur, page, texte in seance["prises"]:
            nom = min((x.portee(m) for mo in motifs if (m := mo.search(texte))), default=None)
            if r := x.premiere(nom, x.portee(msig.search(texte)) if msig else None):
                occurrences.append((date, orateur, f"{url}#page={page}", texte, *r))
    return [x.fiche(date, orateur, "", lien, x.passage(texte, a, b), forme if msig else None)
            for date, orateur, lien, texte, a, b, forme in x.repartir(occurrences, combien, forme=(lambda t: t[6]) if msig else None)]


if __name__ == "__main__":
    if len(sys.argv) > 3 and sys.argv[1] == "--synchroniser":
        i = _synchroniser(int(sys.argv[2]), int(sys.argv[3]), journal=True)
        print(len(i["seances"]), "séances dans le corpus,", len(i["echecs"]), "échecs")
        sys.exit(0)
    expr = sys.argv[1] if len(sys.argv) > 1 else "Sur Global"
    d, f = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (2012, 2026)
    print(json.dumps(chercher(expr, d, f), ensure_ascii=False, indent=1))
