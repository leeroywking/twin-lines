"""Merge the judges' scores with the candidates and write results.md / results.json."""
import glob
import json
from collections import Counter

cands = {c["id"]: c for c in json.load(open("all_candidates.json"))}
scores, picks = {}, {}
for path in sorted(glob.glob("judged/batch_*.json")):
    d = json.load(open(path))
    for k, v in d["scores"].items():
        scores[int(k)] = int(v)
    for p in d["picks"]:
        picks[int(p["id"])] = p

missing = sorted(set(cands) - set(scores))
print(f"judged {len(scores)}/{len(cands)}; missing {len(missing)}")
print("score histogram:", dict(sorted(Counter(scores.values()).items())))
for src in ("grammar", "corpus"):
    ids = [i for i in scores if cands[i]["src"] == src]
    good = [i for i in ids if scores[i] >= 6]
    print(f"{src}: {len(good)}/{len(ids)} scored 6+")


def render(c, filler):
    lines = [c["line1"].replace("___", filler), c["line2"].replace("___", filler)]
    if c["tail"]:
        lines.append(c["tail"])
    return lines


ranked = sorted((i for i in scores if scores[i] >= 6),
                key=lambda i: (-scores[i], cands[i]["lead_px"]))
out = []
with open("results.md", "w") as f:
    f.write("# Twin lines: judged results\n\n")
    for i in ranked:
        c, p = cands[i], picks.get(i, {})
        filler = p.get("filler") or "a fish expert"
        lines = render(c, filler)
        out.append(dict(id=i, score=scores[i], src=c["src"], chars=c["chars"],
                        lead_px=c["lead_px"], template=render(c, "___"), filler=filler,
                        why=p.get("why", "")))
        f.write(f"**{scores[i]}/10** · {c['chars']}-char lead-in · {c['lead_px']}px apart · {c['src']}\n\n")
        f.write("```\n" + "\n".join(lines) + "\n```\n")
        if p.get("why"):
            f.write(f"_{p['why']}_\n")
        f.write("\n")
json.dump(out, open("results.json", "w"), indent=1)
print(f"wrote {len(out)} results")
for r in out[:40]:
    print(r["score"], "|", " / ".join(cands[r["id"]]["line1" if False else "line1"].replace("___", r["filler"]).split("\n")),
          "/", cands[r["id"]]["line2"].replace("___", r["filler"]), "/", cands[r["id"]]["tail"])
