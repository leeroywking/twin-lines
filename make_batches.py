"""Merge grammar and corpus candidates and split them into judging batches."""
import json
import os
import random

N_BATCHES = 8
N_CORPUS = 150
random.seed(3)

grammar = json.load(open("candidates_grammar.json"))
corpus = sorted(json.load(open("candidates.json")), key=lambda x: -x["score"])[:N_CORPUS]
allc = []
for src, lst in (("grammar", grammar), ("corpus", corpus)):
    for x in lst:
        allc.append(dict(src=src, line1=x["line1"], line2=x["line2"], tail=x["tail"],
                         chars=x["chars"], lead_px=x["lead_px"]))
random.shuffle(allc)
for i, x in enumerate(allc):
    x["id"] = i
json.dump(allc, open("all_candidates.json", "w"), indent=1)

os.makedirs("batches", exist_ok=True)
os.makedirs("judged", exist_ok=True)
size = -(-len(allc) // N_BATCHES)
for b in range(N_BATCHES):
    with open(f"batches/batch_{b}.txt", "w") as f:
        for x in allc[b * size:(b + 1) * size]:
            tail = f" / {x['tail']}" if x["tail"] else ""
            f.write(f"{x['id']}: {x['line1']} / {x['line2']}{tail}\n")
print(f"{len(allc)} candidates in {N_BATCHES} batches of up to {size}")
