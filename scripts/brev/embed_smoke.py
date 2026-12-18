"""Live checks of the bge-m3 embedding + reranker servers (FR-LAW-01, #21),
run by `scripts/brev.sh smoke` through the embedding tunnel. Stdlib only, so
it runs on the host's python3. Never prints the API key.

1. the dense server rejects a request with no key
2. dense: 1024-dim vectors, and an Arabic clause is closer to its French
   counterpart than to an unrelated French clause (the issue's acceptance)
3. sparse: token_classify scores line up with /tokenize and give weights
4. rerank: the French counterpart ranks first for the Arabic query
"""
import json
import math
import os
import sys
import urllib.error
import urllib.request

KEY = os.environ["BREV_SMOKE_KEY"]
DENSE = os.environ.get("BREV_SMOKE_DENSE", "http://localhost:8002")
SPARSE = os.environ.get("BREV_SMOKE_SPARSE", "http://localhost:8003")
RERANK = os.environ.get("BREV_SMOKE_RERANK", "http://localhost:8004")
SPECIALS = {0, 1, 2, 3}
failures = 0

ARABIC = "تحدد فترة التجربة بستة أشهر على الأكثر، ويمكن للمستخدم إنهاء علاقة العمل خلالها دون تعويض."
FRENCH_MATCH = "La période d'essai est fixée à six mois au maximum ; l'employeur peut rompre la relation de travail pendant cette période sans indemnité."
FRENCH_OTHER = "Le prix est payable en dinars algériens dans un délai de trente jours à compter de la réception de la facture."


def call(url, body, key=KEY):
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read())


def check(name, passed, detail=""):
    global failures
    failures += 0 if passed else 1
    print(f"  {'✓' if passed else '✗'} {name}" + (f" — {detail}" if detail else ""))


def cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    return dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


def run(name, fn):
    try:
        fn()
    except (urllib.error.URLError, KeyError, ValueError, TypeError) as e:
        check(name, False, f"{type(e).__name__}: {e}")


def no_key():
    try:
        call(f"{DENSE}/v1/embeddings", {"model": "bge-m3", "input": ["x"]}, key=None)
        check("dense server rejects requests with no key", False, "answered without a key")
    except urllib.error.HTTPError as e:
        check("dense server rejects requests with no key", e.code == 401, f"HTTP {e.code}")


def dense():
    body = call(f"{DENSE}/v1/embeddings", {"model": "bge-m3", "input": [ARABIC, FRENCH_MATCH, FRENCH_OTHER]})
    ar, fr, other = [row["embedding"] for row in sorted(body["data"], key=lambda r: r["index"])]
    check("dense vectors are 1024-dim", len(ar) == 1024, f"{len(ar)} dims")
    match, unrelated = cosine(ar, fr), cosine(ar, other)
    check("Arabic clause is closer to its French counterpart", match > unrelated, f"match {match:.3f} vs unrelated {unrelated:.3f}")


def sparse():
    body = call(f"{SPARSE}/pooling", {"model": "bge-m3", "task": "token_classify", "input": [ARABIC]})
    scores = body["data"][0]["data"]
    tokens = call(f"{SPARSE}/tokenize", {"model": "bge-m3", "prompt": ARABIC})["tokens"]
    aligned = len(scores) in (len(tokens), len([t for t in tokens if t not in SPECIALS]))
    check("sparse scores line up with /tokenize", aligned, f"{len(scores)} scores, {len(tokens)} tokens")
    flat = [s[0] if isinstance(s, list) else s for s in scores]
    check("sparse vector has positive weights", sum(1 for s in flat if s > 0) > 0, f"{sum(1 for s in flat if s > 0)} weighted tokens")


def rerank():
    body = call(f"{RERANK}/v1/rerank", {"model": "bge-reranker-v2-m3", "query": ARABIC, "documents": [FRENCH_OTHER, FRENCH_MATCH]})
    best = max(body["results"], key=lambda r: r["relevance_score"])
    check("reranker puts the French counterpart first", best["index"] == 1, f"best index {best['index']} ({best['relevance_score']:.3f})")


print("bge-m3 embeddings + reranker (through the embedding tunnel):")
run("dense server rejects requests with no key", no_key)
run("dense embeddings", dense)
run("sparse embeddings", sparse)
run("reranker", rerank)
sys.exit(1 if failures else 0)
