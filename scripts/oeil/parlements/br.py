"""Brésil : discours prononcés en plénière de la Câmara dos Deputados (Discursos e Notas Taquigráficas).

Source : le moteur officiel de recherche des discours de la Câmara (« sitaqweb », recherche dans le texte intégral,
sans clé ni compte). Il rend une liste de discours (date, séance, phase, orateur, parti-État) ; chaque discours
trouvé est ensuite ouvert et relu pour vérifier l'expression exacte. L'API dadosabertos.camara.leg.br ne sert pas
ici : elle ne cherche pas dans le texte et ne donne les discours que député par député.

Particularité constatée le 16/11/2026 : le moteur ne trouve les discours récents (2023 et après) qu'avec la
graphie SANS accents, et les anciens qu'avec les accents. La requête envoie donc les deux graphies reliées par « or ».

    python scripts/oeil/parlements/br.py "Sul Global" 2012 2026
"""
import html
import json
import re
import sys
from urllib.parse import urlencode

try:
    from . import _debrin as c
    from . import _extraits as x
except ImportError:  # exécution directe du fichier
    import _debrin as c
    import _extraits as x

NOM = "Brésil"
CHAMBRE = "Câmara dos Deputados (plénière)"
LANGUE = "pt"
SOURCE = "https://www.camara.leg.br/internet/sitaqweb/pesquisaDiscursos.asp"

BASE = "https://www.camara.leg.br/internet/sitaqweb/"
PAUSE = 1.5
PAGE = 200
MAX_DISCOURS = 500   # au-delà, on ne relit plus les discours : compteur du moteur, non vérifié
_TOTAL = re.compile(r"\d+\s+a\s+\d+\s+de\s+([\d.]+)\s+documentos")
_LIGNE = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S)
_CASE = re.compile(r"<td[^>]*>(.*?)</td>", re.S)


def _texte(fragment: str) -> str:
    sans = re.sub(r"<script.*?</script>|<style.*?</style>|<!--.*?-->", " ", fragment, flags=re.S | re.I)
    return c.plat(html.unescape(re.sub(r"<[^>]+>", " ", sans)))


def _requete(expression: str) -> str:
    """Phrase entre guillemets, dans ses deux graphies (avec et sans accents) : voir l'en-tête du fichier."""
    e = c.plat(expression.replace('"', " "))
    nu = c.sans_accents(e)
    return f'"{e}"' if nu == e else f'"{e}" or "{nu}"'


def _page(expression: str | None, du: str, au: str, page: int = 1, taille: int = PAGE, frais: bool = False) -> tuple[int, list[dict]]:
    """(nombre total annoncé par le moteur, discours de la page). Dates au format jj/mm/aaaa."""
    p = {"txOrador": "", "txPartido": "", "txUF": "", "dtInicio": du, "dtFim": au, "txSumario": "",
         "basePesq": "plenario", "CampoOrdenacao": "dtSessao", "PageSize": taille, "TipoOrdenacao": "ASC",
         "txTexto": _requete(expression) if expression else "", "CurrentPage": page}
    h = c.obtenir("br", BASE + "resultadoPesquisaDiscursos.asp", p, pause=PAUSE, age_max=24 if frais else None)
    if "Nenhum discurso encontrado" in h:
        return 0, []
    m = _TOTAL.search(_texte(h))
    if not m:
        if "Não foi possível realizar a pesquisa" in h or "o foi poss" in h:
            raise RuntimeError(f"br : le moteur refuse la requête {p['txTexto']!r} (« Não foi possível realizar a pesquisa »)")
        raise RuntimeError(f"br : page de résultats inattendue : {_texte(h)[:300]}")
    discours = []
    for ligne in _LIGNE.findall(h):
        lien = re.search(r'href="\s*(TextoHTML\.asp\?[^"]+)"', ligne, re.S)
        cases = _CASE.findall(ligne)
        if not lien or len(cases) < 6 or not re.match(r"\s*\d\d/\d\d/\d{4}", cases[0]):
            continue
        q = dict((k.strip(), v.strip()) for k, v in
                 (kv.split("=", 1) for kv in html.unescape(lien.group(1)).split("?", 1)[1].split("&") if "=" in kv))
        j, mth, a = cases[0].strip().split("/")
        orateur, _, parti = _texte(cases[5]).rpartition(", ")
        if not orateur:
            orateur, parti = parti, ""
        garde = ("etapa", "nuSessao", "nuQuarto", "nuOrador", "nuInsercao", "dtHorarioQuarto", "sgFaseSessao", "Data", "txApelido")
        discours.append({"date": f"{a}-{mth}-{j}", "seance": _texte(cases[1]), "phase": _texte(cases[2]),
                         "orateur": orateur.strip(), "parti": "" if set(parti) <= {"-"} else parti.strip(),
                         "heure": q.get("dtHorarioQuarto", ""),
                         "url": BASE + "TextoHTML.asp?" + urlencode({k: q[k] for k in garde if k in q})})
    return int(m.group(1).replace(".", "")), discours


def _bornes(annee: int) -> tuple[str, str, bool]:
    return f"01/01/{annee}", f"31/12/{annee}", annee >= c.annee_en_cours()


def _tous(expression: str, annee: int) -> tuple[int, list[dict]]:
    du, au, frais = _bornes(annee)
    total, discours = _page(expression, du, au, 1, frais=frais)
    page = 1
    while len(discours) < total and page < 100:
        page += 1
        _, lot = _page(expression, du, au, page, frais=frais)
        if not lot:
            break
        discours += lot
    vus, uniques = set(), []
    for d in discours:
        if d["url"] not in vus:
            vus.add(d["url"])
            uniques.append(d)
    return total, sorted(uniques, key=lambda d: (d["date"], d["heure"], d["url"]))


def _verifier(d: dict, motif: re.Pattern, motif_nu: re.Pattern) -> dict | None:
    """Ouvre le discours et rend sa fiche si l'expression exacte y figure (avec ou sans accents), sinon None."""
    texte = _texte(c.obtenir("br", d["url"], pause=PAUSE))
    m = motif.search(texte) or motif_nu.search(c.sans_accents(texte))
    if not m:
        return None
    return {"date": d["date"], "orateur": d["orateur"], "parti": d["parti"], "url": d["url"], "extrait": c.extrait(texte, m)}


def chercher(expression: str, debut: int = 2000, fin: int = 2026) -> dict:
    """Discours en plénière qui contiennent l'expression exacte, par année civile."""
    ans = c.annees(debut, fin)
    par_an = {a: 0 for a in ans}
    if not ans:
        return {"par_an": par_an, "premiere": None, "exemples": [], "limites": "Période vide."}
    motif, motif_nu = c.motif(expression), c.motif(c.sans_accents(expression))
    annonce = {a: _page(expression, *_bornes(a)[:2], 1, 10, frais=_bornes(a)[2])[0] for a in ans}
    total = sum(annonce.values())
    perimetre = ("discours de la base « Plenário » de la Câmara dos Deputados : séances de la Chambre, séances conjointes du "
                 "Congrès (orateurs sénateurs et invités compris) et discours remis par écrit ; commissions et Sénat non couverts")

    if total > MAX_DISCOURS:
        premiere, exemples = None, []
        for a in ans:   # première occurrence : on relit les discours de la première année qui en a, dans l'ordre
            if annonce[a] and premiere is None:
                for d in _tous(expression, a)[1][:40]:
                    premiere = _verifier(d, motif, motif_nu)
                    if premiere:
                        break
        for a in reversed(ans):
            if annonce[a] and not exemples:
                du, au, frais = _bornes(a)
                derniers = sorted(_page(expression, du, au, max(1, -(-annonce[a] // PAGE)), frais=frais)[1],
                                  key=lambda d: (d["date"], d["heure"]), reverse=True)
                exemples = [f for f in (_verifier(d, motif, motif_nu) for d in derniers[:8]) if f][:5]
        return {"par_an": annonce, "premiere": premiere, "exemples": exemples,
                "limites": (f"Expression trop fréquente ({total} discours) pour tout relire : le compte est le compteur du "
                            f"moteur officiel (phrase entre guillemets, avec et sans accents), non relu ; seuls la première "
                            f"occurrence et les exemples sont vérifiés dans le texte. Unité : le discours. Périmètre : {perimetre}.")}

    occurrences, faux = [], 0
    for a in ans:
        if not annonce[a]:
            continue
        for d in _tous(expression, a)[1]:
            f = _verifier(d, motif, motif_nu)
            if f:
                occurrences.append(f)
                par_an[a] += 1
            else:
                faux += 1
    return {"par_an": par_an,
            "premiere": occurrences[0] if occurrences else None,
            "exemples": occurrences[::-1][:5],
            "limites": (f"Compte des discours rendus par le moteur officiel puis relus un à un ({total} annoncés, {faux} "
                        f"écarté(s) faute de l'expression exacte dans le texte). Le compte dépend du rappel du moteur, qui "
                        f"traite mal les accents (les deux graphies sont demandées) : un discours qu'il ne remonte pas n'est "
                        f"pas compté. Périmètre : {perimetre}.")}


def volume(debut: int = 2000, fin: int = 2026) -> dict | None:
    """Nombre total de discours de la base « Plenário » par an (compteur du moteur, recherche sans mot)."""
    return {a: _page(None, *_bornes(a)[:2], 1, 10, frais=_bornes(a)[2])[0] for a in c.annees(debut, fin)}


# En-tête de la page d'un discours : « Discurso do(a) Deputado(a) X em 11/06/2025 às 14:40 CÂMARA DOS DEPUTADOS - DETAQ
# Sessão: 103.2025 Hora: 14:40 Fase: BC Orador: X, PT-CE Data: 11/06/2025 ». Le discours commence après.
_ENTETE = re.compile(r"\A.{0,400}?Orador: .{0,160}?Data: \d{2}/\d{2}/\d{4}\s*")


def extraits(expression, annee: int, combien: int = 120, sigles=None) -> list[dict]:
    """Jusqu'à `combien` discours de l'année civile qui contiennent l'expression exacte (avec ou sans accents),
    répartis sur toute l'année : la liste complète des discours de l'année rendus par le moteur est lue (tri par date
    et heure), puis on y tire un échantillon régulier ; chaque discours tiré est ouvert et relu, et remplacé par un
    autre si l'expression exacte n'y est pas. Extrait d'environ 600 caractères autour de l'expression.
    `expression` est le nom cherché (ou une liste de formes du nom). `sigles`, en option, est une liste de sigles
    cherchés en plus, en capitales et isolés (voir `x.motif_sigles`) : le moteur est interrogé aussi sur chaque sigle,
    les listes sont réunies sans doublon, un discours est gardé s'il a le nom ou un sigle, l'extrait est centré sur la
    première forme rencontrée et chaque fiche porte « forme » (« nom », « sigle » ou « les deux »). Seuls les
    discours tirés sont relus : `x.dernier["moteur"]` donne le partage de toute la liste d'après le moteur (discours
    rendus pour le nom seul, pour un sigle seul, pour les deux). Sans `sigles`, rien ne change."""
    noms, msig = x.noms(expression), x.motif_sigles(sigles)
    motifs = [(c.motif(n), c.motif(c.sans_accents(n))) for n in noms]
    listes = {terme: _tous(terme, annee)[1] for terme in noms + (list(sigles) if msig else [])}
    discours = {}
    for liste in listes.values():
        for d in liste:
            discours.setdefault(d["url"], d)
    discours = sorted(discours.values(), key=lambda d: (d["date"], d["heure"], d["url"]))   # même tri que `_tous`

    def relire(d: dict) -> dict | None:
        texte = _ENTETE.sub("", _texte(c.obtenir("br", d["url"], pause=PAUSE)))
        nu = c.sans_accents(texte)
        # même repérage que `_verifier` : avec les accents, sinon sans
        nom = min((x.portee(m) for motif, motif_nu in motifs if (m := motif.search(texte) or motif_nu.search(nu))), default=None)
        o = x.premiere(nom, x.portee(msig.search(texte)) if msig else None)
        if o is None:
            return None
        return x.fiche(d["date"], d["orateur"], d["parti"], d["url"], x.passage(texte, o[0], o[1]), o[2] if msig else None)

    sortie = x.tirer(discours, combien, relire)
    if msig:
        par_nom = {d["url"] for n in noms for d in listes[n]}
        par_sigle = {d["url"] for g in sigles for d in listes[g]}
        x.dernier["moteur"] = {"nom": len(par_nom - par_sigle), "sigle": len(par_sigle - par_nom), "les deux": len(par_nom & par_sigle)}
    return sortie


if __name__ == "__main__":
    expr = sys.argv[1] if len(sys.argv) > 1 else "Sul Global"
    d, f = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (2012, 2026)
    print(json.dumps(chercher(expr, d, f), ensure_ascii=False, indent=1))
