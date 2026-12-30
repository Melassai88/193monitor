"""Traduit et classe ce qui est nouveau : titres de presse et interventions au parlement, en français et en anglais.

    python collecte/traduire.py                    ->  docs/data/lu_presse.json, lu_parlements.json
    python collecte/traduire.py --compter          ->  nombre de textes à lire (rien d'autre)

Interroge un modèle ouvert lancé à côté, sur la même machine (llama.cpp, http://127.0.0.1:8080). Aucune clé, aucun service extérieur.
Deux temps : traduire chaque texte, puis dire quel narratif sur l'ONU il défend, s'il en défend un.
"""
import json
import sys
import time
from pathlib import Path

import httpx

R = Path(__file__).resolve().parents[1]
D = R / "docs" / "data"
API = "http://127.0.0.1:8080/v1/chat/completions"
N = json.loads((R / "collecte" / "narratifs.json").read_text())

TITRES = """You translate press headlines for a professional website about the United Nations. Each line is a headline in its own language, preceded by its number and the country of the newspaper.
For each headline return "i" (its number), "fr" (the headline in French) and "en" (the headline in English).
Rules: faithful translation in the style of a newspaper headline; add nothing, drop nothing, soften nothing; if the headline is already in that language, copy it. Leave out a newspaper or section name stuck to the headline. Never use a long dash. In French write « ONU », « Conseil de sécurité », « Secrétaire général »; in English write "UN", "Security Council", "Secretary-General".

Headlines:
"""
EXTRAITS = """You translate statements made in parliaments for a professional website about the United Nations. Each excerpt is in its own language and may start or end in the middle of a sentence.
For each excerpt return "i" (its number), "fr" and "en": the passage that names the United Nations, 15 to 45 words, readable on its own, in French and in English.
Rules: translate the speaker's own words, in the first person when the speaker uses it; no summary, no comment, no addition. Both languages carry the same passage. Mark a cut with [...]. Never use a long dash.

Excerpts:
"""
CLASSER = """Below are numbered claims about the United Nations, then numbered texts.
A text carries a claim only if it DEFENDS that claim, in the same direction, or reports someone who defends it. Most texts carry none: they report a fact, or mention the UN only as a place, a source or a setting. In that case answer 0. If you hesitate, answer 0.
Also say "p": 1 if the text is about the United Nations (the Organization, its bodies, agencies, officials, experts, resolutions, or what states say there), 0 if the letters stand for something else.
Return for each text "i" (its number), "k" (the claim number, or 0) and "p".

Claims:
""" + "\n".join(f"{x['k']}. {x['en']} [{x['d']}]" for x in N) + "\n\nTexts:\n"


def forme(champs):
    e = {"type": "object", "properties": {c: {"type": "integer" if c in "ikp" else "string"} for c in champs}, "required": list(champs)}
    return {"type": "json_schema", "json_schema": {"name": "r", "schema": {"type": "object", "properties": {"r": {"type": "array", "items": e}}, "required": ["r"]}}}


def demander(consigne, textes, champs, longueur):
    """Une question pour un petit lot ; un lot mal rendu est redemandé texte par texte."""
    q = {"messages": [{"role": "user", "content": consigne + "\n".join(f"[{i + 1}] {t}" for i, t in enumerate(textes))}], "temperature": 0, "max_tokens": longueur * len(textes) + 60,
         "response_format": forme(champs), "cache_prompt": True}
    try:
        r = json.loads(httpx.post(API, json=q, timeout=1500).json()["choices"][0]["message"]["content"])["r"]
        x = {z["i"] - 1: z for z in r if 0 < z["i"] <= len(textes)}
        if len(x) == len(textes):
            return [x[i] for i in range(len(textes))]
    except (httpx.HTTPError, KeyError, ValueError, TypeError) as e:
        print("  lot refusé :", type(e).__name__, flush=True)
    if len(textes) == 1:
        return [None]
    return [demander(consigne, [t], champs, longueur)[0] for t in textes]


propre = lambda s: " ".join(s.replace(" — ", " - ").replace("—", "-").split())


def lire(textes, consigne, lot, longueur, fin):
    """{id: texte} -> {id: [fr, en, narratif, parle de l'ONU]}, en s'arrêtant à l'heure dite."""
    X, ids = {}, list(textes)
    for a in range(0, len(ids), lot):
        if time.time() > fin:
            print("temps écoulé, la suite au prochain passage", flush=True)
            break
        l = ids[a:a + lot]
        T = demander(consigne, [textes[i] for i in l], ("i", "fr", "en"), longueur)
        bons = [(i, t) for i, t in zip(l, T) if t and t["fr"].strip() and t["en"].strip()]
        if not bons:
            continue
        K = demander(CLASSER, [propre(t["en"]) for _, t in bons], ("i", "k", "p"), 24)
        for (i, t), k in zip(bons, K):
            X[i] = [propre(t["fr"]), propre(t["en"]), k["k"] if k and 0 <= k["k"] <= 33 else 0, int(bool(k["p"])) if k else 1]
        print(f"  {min(a + lot, len(ids))}/{len(ids)}", flush=True)
    return X


def attente():
    """Ce que la page montre et qui n'est pas encore lu, le plus récent d'abord."""
    P = json.loads((D / "presse.json").read_text())["titres"]
    E = sorted(((f.stem, e) for f in (D / "parlements").glob("*.json") for e in json.loads(f.read_text())["i"]), key=lambda x: x[1]["d"], reverse=True)
    tout = {"lu_presse.json": {x["id"]: f"({x['p'].upper()}) {x['t'][:260]}" for x in P}, "lu_parlements.json": {e["id"]: f"({c.upper()}) {e['t'][:900]}" for c, e in E}}
    lus = {f: {i: v for i, v in (json.loads((D / f).read_text()) if (D / f).exists() else {}).items() if i in tout[f]} for f in tout}
    return {f: {i: t for i, t in tout[f].items() if i not in lus[f]} for f in tout}, lus


def main():
    todo, lus = attente()
    if "--compter" in sys.argv:
        print(sum(map(len, todo.values())))
        return
    fin = time.time() + 60 * 60
    for f, consigne, lot, longueur in (("lu_presse.json", TITRES, 10, 130), ("lu_parlements.json", EXTRAITS, 4, 260)):
        print(f, len(todo[f]), "à lire", flush=True)
        lus[f] |= lire(todo[f], consigne, lot, longueur, fin)
        (D / f).write_text(json.dumps(lus[f], ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
