"""Les titres de presse qui nomment l'ONU, dans les journaux du panel de l'étude qui publient une liste ouverte de leurs articles récents.

    python collecte/presse.py     ->  docs/data/presse.json

Chaque journal est lu une fois par passage, à l'adresse qu'il annonce lui-même aux moteurs (plan d'actualités ou fil). On ne garde que le titre, la date et le lien.
Le tri est celui de l'étude : le titre doit nommer l'Organisation, dans la langue du journal.
"""
import asyncio
import datetime as dt
import gzip
import hashlib
import html
import json
import re
import unicodedata
from email.utils import parsedate_to_datetime
from pathlib import Path

import httpx

R = Path(__file__).resolve().parents[1]
F = R / "docs" / "data" / "presse.json"
JOURNAUX = json.loads((R / "collecte" / "journaux.json").read_text())
AGENT = {"User-Agent": "193monitor/1.0 (+https://193monitor.org) feed reader"}
GARDE = 14          # jours affichés ; les comptes par jour et par pays, eux, sont gardés (presse_jours.json)
MOTIF = re.compile("|".join([
    r"\bUN\b(?!-(?:British|American|Australian|Islamic))", r"\bU\.N\.", r"United Nations",                       # anglais, allemand, coréen
    r"\bONU\b", r"\bOnu\b", r"Nations [Uu]nies", r"\bonusien", r"Nazioni Unite", r"Naciones Unidas", r"Nações Unidas",
    r"\bUNO\b", r"\bUno-", r"Vereinten? Nationen",
    r"\bVN\b", r"Verenigde Naties",
    r"国連", r"유엔", r"联合国", r"聯合國",
    r"\bPBB\b", r"Perserikatan Bangsa-Bangsa",
    r"\bООН\b", r"\bBM\b", r"Birleşmiş Milletler",
    r"الأمم المتحدة", r"أممي", r"الأممي", r"أممية", r"الأممية",
    r"संयुक्त राष्ट्र", r"यूएन", r"Verenigde Nasies", r"Umoja wa Mataifa"]))
PAS_ONU = re.compile(r"Kim Jong[ -]?[Uu]n|Jong[ -]Un\b|\bUN[- ](?:po(?:co|quito)|día|año|hombre|mujer|niño|jour|homme|peu|an)\b")
AUTRE_CASSE = {"es": r"\bonu\b|naciones unidas", "pt": r"\bonu\b|nações unidas", "it": r"\bonu\b|nazioni unite", "fr": r"\bonu\b|nations unies", "en": r"united nations",
               "de": r"vereinte[nr]? nationen", "nl": r"verenigde naties", "id": r"perserikatan bangsa", "tr": r"birleşmiş milletler", "ru": r"\bоон\b"}


def nomme(t, lg):
    if PAS_ONU.search(t):
        return False
    if t.isupper():          # un titre tout en capitales ne dit rien d'un sigle : il faut le nom entier
        return bool(re.search(AUTRE_CASSE.get(lg, r"(?!)").replace(r"\bonu\b|", ""), t, re.I))
    return bool(MOTIF.search(t) or (lg in AUTRE_CASSE and re.search(AUTRE_CASSE[lg], t.replace("’", "'"), re.I)))


def cle(t):
    return re.sub(r"\W+", " ", unicodedata.normalize("NFKC", t).lower()).strip()


def propre(x):
    x = re.sub(r"<!\[CDATA\[|\]\]>", "", html.unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", x)))
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"</?[a-zA-Z][^>]*>", "", x))).strip()


def quand(x):
    x = x.strip()
    for f in (lambda: dt.datetime.fromisoformat(x.replace("Z", "+00:00")), lambda: parsedate_to_datetime(x)):
        try:
            d = f()
            return (d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)).astimezone(dt.timezone.utc)
        except (ValueError, TypeError, IndexError):
            pass


def articles(t):
    """(titre, lien, date) de chaque article d'un plan d'actualités ou d'un fil."""
    un = lambda b, *n: next((m[1] for x in n if (m := re.search(rf"<(?:\w+:)?{x}(?:\s[^>]*)?>(.*?)</(?:\w+:)?{x}>", b, re.S | re.I))), "")
    for b in re.findall(r"<(?:url|item|entry)[\s>].*?</(?:url|item|entry)>", t, re.S | re.I):
        lien = propre(un(b, "loc", "link"))
        if not lien.startswith("http"):
            m = re.search(r"<link[^>]+href=[\"']([^\"']+)", b, re.I)
            lien = html.unescape(m[1]) if m else ""
        titre = propre(un(b, "title"))
        if titre and lien.startswith("http"):
            yield titre, lien, quand(propre(un(b, "publication_date", "pubDate", "published", "updated", "date", "lastmod")) or "")


async def lire(c, sem, j):
    async with sem:
        try:
            r = await c.get(j["url"])
            if r.status_code != 200:
                return j, None, r.status_code
            b = gzip.decompress(r.content) if r.content[:2] == b"\x1f\x8b" else r.content
            enc = re.search(rb'encoding=["\']([\w-]+)', b[:200])
            return j, list(articles(b.decode(enc[1].decode() if enc else "utf-8", "replace"))), 200
        except Exception as e:
            return j, None, type(e).__name__


async def main():
    ici = dt.datetime.now(dt.timezone.utc)
    vieux = json.loads(F.read_text()) if F.exists() else {"titres": [], "jours": {}}
    sem = asyncio.Semaphore(50)
    async with httpx.AsyncClient(headers=AGENT, follow_redirects=True, timeout=20, limits=httpx.Limits(max_connections=60)) as c:
        lus = await asyncio.gather(*(lire(c, sem, j) for j in JOURNAUX))
    T = {x["id"]: x for x in vieux["titres"]}
    connus = {(x["j"], cle(x["t"])) for x in vieux["titres"]}
    marche, neufs, vus = 0, 0, 0
    for j, L, _ in lus:
        marche += bool(L)
        for t, u, d in L or []:
            vus += 1
            d = min(d or ici, ici)
            if ici - d > dt.timedelta(days=4) or not nomme(t, j["lg"]) or (j["id"], cle(t)) in connus:
                continue
            i = hashlib.sha1((j["id"] + cle(t)).encode()).hexdigest()[:12]
            T[i] = {"id": i, "p": j["pays"], "j": j["id"], "n": j["nom"], "lg": j["lg"], "d": d.isoformat(timespec="minutes")[:16], "t": t, "u": u}
            connus.add((j["id"], cle(t)))
            neufs += 1
    limite = (ici - dt.timedelta(days=GARDE)).isoformat()
    X = sorted((x for x in T.values() if x["d"] >= limite[:16]), key=lambda x: x["d"], reverse=True)
    if not marche:
        raise SystemExit("aucun journal lisible : la page garde les titres du passage précédent")
    # combien de titres par jour et par pays, sans limite de durée
    H = R / "docs" / "data" / "presse_jours.json"
    jours = json.loads(H.read_text()) if H.exists() else {}
    for j in sorted({x["d"][:10] for x in X})[1 if len(jours) > GARDE else 0:]:
        n = {}
        for x in X:
            if x["d"][:10] == j:
                n[x["p"]] = n.get(x["p"], 0) + 1
        jours[j] = n
    H.write_text(json.dumps(jours, separators=(",", ":"), sort_keys=True))
    F.write_text(json.dumps({"lu": ici.isoformat(timespec="minutes"), "depuis": vieux.get("depuis") or ici.isoformat()[:10], "lisibles": marche, "suivis": len(JOURNAUX),
                             "titres": X}, ensure_ascii=False, separators=(",", ":")))
    print(f"{marche} journaux lisibles sur {len(JOURNAUX)}, {vus} articles vus, {neufs} nouveaux titres sur l'ONU, {len(X)} gardés")
    print("muets :", ", ".join(f"{j['nom']} ({s})" for j, L, s in lus if not L)[:900])


if __name__ == "__main__":
    asyncio.run(main())
