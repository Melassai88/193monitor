"""Ce que l'ONU publie elle-même : résolutions de l'Assemblée, séances et vetos du Conseil de sécurité, contributions payées, dépêches.

    python collecte/onu.py     ->  docs/data/assemblee.json, sessions/<n>.json, conseil.json, vetos.json, contributions.json, depeches.json

Assemblée et Conseil : tableaux de la bibliothèque Dag Hammarskjöld, en anglais et en français. Contributions : tableau d'honneur du Comité des contributions.

Les tableaux des sessions passées et des années passées ne changent plus : ils ne sont relus que s'ils manquent.
"""
import datetime as dt
import html
import json
import re
import sys
import time
from pathlib import Path

import requests

D = Path(__file__).resolve().parents[1] / "docs" / "data"
BASE = "https://ydsftksff8.execute-api.us-east-1.amazonaws.com/dev"          # cadre affiché par research.un.org/en/docs/ga et /sc
AGENT = {"User-Agent": "193monitor/1.0 (+https://193monitor.org)"}
MOIS = {m: k + 1 for k, m in enumerate("january february march april may june july august september october november december".split())}
AUJ = dt.datetime.now(dt.timezone.utc)


def tableau(chemin):
    for essai in range(3):
        try:
            r = requests.get(f"{BASE}/{chemin}", headers=AGENT, timeout=60)
            if r.status_code == 200:
                propre = lambda x: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip()
                return [[propre(c) for c in re.findall(r"<t[dh].*?</t[dh]>", l, re.S)] for l in re.findall(r"<tr.*?</tr>", r.text, re.S)]
            if r.status_code in (403, 404):
                return []
        except requests.RequestException as e:
            print(chemin, type(e).__name__, file=sys.stderr)
        time.sleep(4 * (essai + 1))
    return []


def jour(t):
    m = re.search(r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", t)
    return f"{m[3]}-{MOIS[m[2].lower()]:02d}-{int(m[1]):02d}" if m and m[2].lower() in MOIS else None


def vote(t):
    """« 157-2-12 » -> [157, 2, 12] ; « 157--2 » : personne contre ; « 178-1-Without Vote » : personne ne s'abstient ; None : adoptée sans vote."""
    m = re.search(r"(?<!\d)(\d{1,3})\s*-\s*(\d{0,3})\s*-\s*(\d{1,3}|without vote)?\s*$", t, re.I)
    return [int(m[1]), int(m[2] or 0), int(m[3]) if m[3] and m[3].isdigit() else 0] if m else None


def session(n):
    fr = {l[0]: l[5] for l in tableau(f"render_meeting_ga/garesolutions_{n}/FR") if len(l) == 6}
    R = []
    for l in tableau(f"render_meeting_ga/garesolutions_{n}/EN"):
        if len(l) == 6 and l[0].startswith("A/RES/"):
            d = jour(l[3])
            if d:
                R.append({"n": l[0], "c": l[1].replace("Plenary", ""), "d": d, "v": vote(l[3]), "en": l[5], "fr": fr.get(l[0]) or l[5]})
    return R


def conseil(an):
    fr = {l[0]: l[3] for l in tableau(f"render_meeting/scmeetings_{an}/FR") if len(l) == 5}
    R = []
    for l in tableau(f"render_meeting/scmeetings_{an}/EN"):
        if len(l) != 5 or not l[0].startswith("S/PV"):
            continue
        issues = []
        for m in re.finditer(r"S/RES/(\d+)\s*\((\d{4})\)\s*(\d+)-(\d+)-(\d+)", l[4]):
            issues.append({"t": "res", "n": f"S/RES/{m[1]}({m[2]})", "v": [int(m[3]), int(m[4]), int(m[5])]})
        for m in re.finditer(r"Draft resolution (S/\d{4}/\d+) vetoed by (.+?) (\d+)-(\d+)-(\d+)", l[4]):
            issues.append({"t": "veto", "n": m[1], "par": [x.strip() for x in m[2].split(",")], "v": [int(m[3]), int(m[4]), int(m[5])]})
        for m in re.finditer(r"Draft resolution (S/\d{4}/\d+) was not adopted (\d+)-(\d+)-(\d+)", l[4]):
            issues.append({"t": "rejet", "n": m[1], "v": [int(m[2]), int(m[3]), int(m[4])]})
        issues += [{"t": "prst", "n": x} for x in re.findall(r"S/PRST/\d{4}/\d+", l[4])]
        R.append({"n": l[0], "d": jour(l[1]), "p": l[2], "en": l[3], "fr": fr.get(l[0]) or l[3], "i": issues})
    return R


# voté, mais absent du tableau de la bibliothèque
COMPLEMENT = {80: [{"n": "A/RES/80/288", "c": "", "d": "2026-07-06", "v": [153, 1, 0], "en": "New Partnership for Africa's Development: progress in implementation and international support",
                    "fr": "Nouveau Partenariat pour le développement de l'Afrique : progrès accomplis dans la mise en œuvre et appui international"}]}


def ecrire(f, x):
    p = D / f
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(x, ensure_ascii=False, separators=(",", ":")))


def lire(f, defaut):
    p = D / f
    return json.loads(p.read_text()) if p.exists() else defaut


def tient(neuf, ancien):
    """Une source en panne ne vide jamais la page : le nouveau tableau ne remplace l'ancien que s'il n'est pas nettement plus court."""
    return bool(neuf) and len(neuf) >= .8 * len(ancien or [])


def assemblee():
    s = AUJ.year - 1945 - (AUJ.month < 9)
    S = {}
    for n in range(75, s + 1):
        f = f"sessions/{n}.json"
        S[n] = lire(f, [])
        if n >= s - 1 or not S[n]:
            neuf = list({r["n"]: r for r in COMPLEMENT.get(n, []) + session(n)}.values())
            if tient(neuf, S[n]):
                S[n] = neuf
                ecrire(f, neuf)
    # chaque année civile, entière et arrêtée au même jour que la dernière résolution connue
    toutes = [r for L in S.values() for r in L]
    dernier = max(r["d"] for r in toutes)
    md = dernier[5:]          # on compare chaque année à la date de la dernière résolution publiée, pas au jour de lecture
    A = {}
    for a in range(2021, AUJ.year + 1):
        L = [r for r in toutes if r["d"][:4] == str(a)]
        J = [r for r in L if r["d"][5:] <= md]
        A[a] = {"r": len(L), "v": sum(r["v"] is not None for r in L), "rj": len(J), "vj": sum(r["v"] is not None for r in J)}
    ecrire("assemblee.json", {"lu": LU, "dernier": dernier, "annees": A, "sessions": {str(n): S[n] for n in (s - 1, s)}, "avant": [n for n in S if n < s - 1]})
    print("Assemblée", {n: (len(L), sum(x["v"] is None for x in L)) for n, L in S.items()}, A)


def conseils():
    x = lire("conseil.json", {"annees": {}})
    V = {str(a): conseil(a) for a in (AUJ.year - 1, AUJ.year)}
    x = {"lu": LU, "annees": {a: (L if tient(L, x["annees"].get(a)) else x["annees"].get(a, [])) for a, L in V.items()}}
    ecrire("conseil.json", x)
    fr = {l[1]: l[3] for l in tableau("render_meeting_veto/sc_veto_list/FR") if len(l) == 5}
    P = [("China", "CHN"), ("France", "FRA"), ("Russian Federation", "RUS"), ("USSR", "RUS"), ("Soviet", "RUS"), ("United Kingdom", "GBR"), ("UK", "GBR"), ("United States", "USA"), ("USA", "USA")]
    L = []
    for l in tableau("render_meeting_veto/sc_veto_list/EN"):
        if len(l) == 5 and jour(l[0]):
            L.append({"d": jour(l[0]), "n": l[1], "p": l[2], "en": l[3], "fr": fr.get(l[1]) or l[3], "par": sorted({c for m, c in P if m in l[4]})})
    connus = {v["n"].split()[0] for v in L if v["n"]}
    for A in x["annees"].values():           # un veto paraît d'abord au tableau des séances
        for r in A:
            for i in r["i"]:
                if i["t"] == "veto" and i["n"] not in connus:
                    L.append({"d": r["d"], "n": i["n"], "p": r["n"], "en": r["en"], "fr": r["fr"], "par": sorted({c for m, c in P if any(m in z for z in i["par"])})})
    L.sort(key=lambda v: v["d"], reverse=True)
    if tient(L, lire("vetos.json", {"v": []})["v"]):
        ecrire("vetos.json", {"lu": LU, "v": L})
    print("Conseil", {a: (len(A), sum(i["t"] == "res" for r in A for i in r["i"]), sum(i["t"] == "veto" for r in A for i in r["i"])) for a, A in x["annees"].items()}, "| vetos depuis 1946 :", len(L), "| sans auteur :", sum(not v["par"] for v in L))


def contributions():
    NOMS = json.loads((Path(__file__).parent / "noms.json").read_text())
    x = lire("contributions.json", {"annees": {}})
    r = requests.get("https://www.un.org/en/ga/contributions/honourroll.shtml", headers=AGENT, timeout=60)
    r.raise_for_status()
    r.encoding = "utf-8"
    G, inconnus = {}, []
    for l in re.findall(r"<tr.*?</tr>", r.text, re.S):
        c = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", z))).strip() for z in re.findall(r"<t[dh].*?</t[dh]>", l, re.S)]
        if len(c) >= 4 and c[0].isdigit():
            try:
                d = dt.datetime.strptime(c[3], "%d-%b-%y")
            except ValueError:
                continue
            n = re.sub(r"\s*\*+$", "", c[1]).strip()
            if n not in NOMS:
                inconnus.append(n)
                continue
            G.setdefault(d.year, {})[NOMS[n]] = [d.strftime("%Y-%m-%d"), int(re.sub(r"[^0-9]", "", c[2]) or 0)]
    for a, L in G.items():
        if len(L) > 5 or a == AUJ.year:          # en janvier, la page passe à la nouvelle année
            if len(L) >= len(x["annees"].get(str(a), {})) * .8:
                x["annees"][str(a)] = L
    x["lu"] = LU
    ecrire("contributions.json", x)
    print("Contributions", {a: len(L) for a, L in x["annees"].items()}, "| noms inconnus :", inconnus)


def depeches():
    from email.utils import parsedate_to_datetime
    x = lire("depeches.json", {})
    for lg, u in (("en", "https://news.un.org/feed/subscribe/en/news/all/rss.xml"), ("fr", "https://news.un.org/feed/subscribe/fr/news/all/rss.xml"), ("com_en", "https://press.un.org/en/rss.xml"), ("com_fr", "https://press.un.org/fr/rss.xml")):
        t = requests.get(u, headers=AGENT, timeout=60).content.decode("utf-8", "replace")
        L = []
        for b in re.findall(r"<item>.*?</item>", t, re.S):
            g = lambda n: re.sub(r"\s+", " ", html.unescape(re.sub(r"<!\[CDATA\[|\]\]>|<[^>]+>", "", (re.search(rf"<{n}[^>]*>(.*?)</{n}>", b, re.S) or [0, ""])[1]))).strip()
            try:
                L.append({"t": html.unescape(g("title")), "u": g("link"), "d": parsedate_to_datetime(g("pubDate")).astimezone(dt.timezone.utc).isoformat(timespec="minutes")[:16]})
            except (ValueError, TypeError):
                pass
        if lg.startswith("com_"):          # communiqués : le titre de chaque séance du Conseil, rattaché à son numéro (SC/16560 en anglais, CS/16560 en français)
            C = x.setdefault("seances", {})
            for z in L:
                if m := re.search(r"/(?:sc|cs)(\d{4,6})\.doc", z["u"]):
                    C.setdefault(m[1], {})[lg[4:]] = [re.sub(r"^(Conseil de sécurité|Security Council)\s*:\s*", "", z["t"]), z["u"]]
        elif L:
            x[lg] = sorted(L, key=lambda z: z["d"], reverse=True)[:30]
    x["lu"] = LU
    ecrire("depeches.json", x)
    print("Dépêches", {k: len(v) for k, v in x.items() if k != "lu"})


LU = AUJ.isoformat(timespec="minutes")

if __name__ == "__main__":
    rates = 0
    for f in (assemblee, conseils, contributions, depeches):
        try:
            f()
        except Exception as e:           # une source en panne n'arrête pas les autres
            rates += 1
            print("ÉCHEC", f.__name__, type(e).__name__, str(e)[:200])
    sys.exit(rates == 4)
