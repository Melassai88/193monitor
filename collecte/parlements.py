"""Ce que les parlements disent de l'ONU : toutes les interventions de l'année qui la nomment, par son nom ou son sigle, avec orateur, date et lien.

    python collecte/parlements.py [codes...]     ->  docs/data/parlements/<code>.json

Reprend les clients de l'étude (scripts/oeil/parlements), un par chambre. Une source en panne garde son dernier relevé et le dit.
"""
import datetime as dt
import hashlib
import importlib
import inspect
import json
import re
import sys
from collections import Counter
from pathlib import Path

R = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(R / "scripts" / "oeil"))
D = R / "docs" / "data" / "parlements"
CODES = ["uk", "us", "ca", "fr", "de", "jp", "za", "in_", "br", "ke", "tr", "ru", "it", "nl", "au", "sg", "cl", "ar", "eu"]          # l'Espagne refuse les programmes : non interrogée
NOM = {"en": "United Nations", "fr": "Nations unies", "it": "Nazioni Unite", "nl": "Verenigde Naties", "ja": "国連", "de": "Vereint* Nationen", "pt": "Nações Unidas",
       "ru": "ООН", "tr": "Birleşmiş Milletler", "es": "Naciones Unidas"}
SIGLES = {"en": ["UN", "U.N."], "fr": ["ONU"], "it": ["ONU"], "es": ["ONU"], "pt": ["ONU"], "de": ["UN", "UNO"], "nl": ["VN"], "tr": ["BM"]}
RECENTES = 40


def releve(code, annee):
    m = importlib.import_module(f"parlements.{code}")
    lg = "en" if m.LANGUE in ("en", "mul") else m.LANGUE
    opt = {"sigles": SIGLES[lg]} if lg in SIGLES and "sigles" in inspect.signature(m.extraits).parameters else {}
    if code == "au":
        opt["complement"] = True
    L, vus = [], set()
    for e in m.extraits(NOM[lg], annee, 5000, **opt):
        k = (e["date"], e["orateur"], e["extrait"])
        if e.get("extrait") and k not in vus:
            vus.add(k)
            L.append({"id": hashlib.sha1("|".join((code, *k)).encode()).hexdigest()[:12], "d": e["date"], "o": re.sub(r"\s+", " ", e["orateur"] or "").strip(), "g": e["parti"] or "",
                      "u": e["url"] or "", "lg": e.get("langue") or lg, "t": e["extrait"]})
    return sorted(L, key=lambda x: x["d"], reverse=True)


def main(codes, resume=True):
    D.mkdir(parents=True, exist_ok=True)
    ici = dt.datetime.now(dt.timezone.utc)
    rate = 0
    for code in codes:
        f = D / f"{code.strip('_')}.json"
        x = json.loads(f.read_text()) if f.exists() else {"code": code.strip("_"), "mois": {}, "i": []}
        try:
            for annee in ([ici.year - 1] if ici.month == 1 else []) + [ici.year]:
                L = releve(code, annee)
                if not L and any(k.startswith(str(annee)) for k in x["mois"]):
                    raise RuntimeError("réponse vide alors que l'année avait déjà des interventions")
                x["mois"] = {k: v for k, v in x["mois"].items() if not k.startswith(str(annee))} | dict(sorted(Counter(e["d"][:7] for e in L).items()))
                deja = {e["id"] for e in L}
                x["i"] = sorted(L + [e for e in x["i"] if e["id"] not in deja and not e["d"].startswith(str(annee))], key=lambda e: e["d"], reverse=True)[:RECENTES]
            x["lu"] = ici.isoformat(timespec="minutes")
            x.pop("panne", None)
            print(code, sum(x["mois"].values()), "interventions, dernière le", x["i"][0]["d"] if x["i"] else "-", flush=True)
        except BaseException as e:
            if isinstance(e, KeyboardInterrupt):
                raise
            rate += 1
            x.setdefault("panne", ici.isoformat()[:10])
            print(code, "ÉCHEC", type(e).__name__, str(e)[:200], flush=True)
        if not x["i"]:          # jamais relevée : la page dit que cette chambre n'est pas suivie en direct
            continue
        f.write_text(json.dumps(x, ensure_ascii=False, separators=(",", ":")))
    if resume:
        index()
    return rate


def index():
    """Une page d'accueil légère : les comptes de chaque chambre et ses trois dernières interventions."""
    X = {}
    for f in sorted(D.glob("*.json")):
        x = json.loads(f.read_text())
        X[f.stem] = {k: x[k] for k in ("lu", "panne", "mois") if k in x} | {"i": x["i"][:3]}
    (D.parent / "parlements.json").write_text(json.dumps(X, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    A = sys.argv[1:]
    if A[:1] == ["--codes"]:
        print(*CODES)
    elif A[:1] == ["--index"]:
        index()
    elif A[:1] == ["--seul"]:          # plusieurs chambres lues en même temps : la page d'accueil est refaite à la fin, une fois
        main(A[1:], resume=False)
    else:
        main(A or CODES)
