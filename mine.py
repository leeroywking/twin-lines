"""Mine 'twin line' templates from the Brown corpus.

A twin-line template is:

    LEAD1 ___ CONN1
    LEAD2 ___ CONN2
    TAIL

where LEAD1 and LEAD2 have identical character counts (so the repeated slot
phrase stacks vertically), and CONN1 / CONN2 (if present) also match in length.

Step 1: pull real clause openings ("frames") that run up to an indefinite noun
        phrase ("a fish expert"-shaped slot).
Step 2: brute-force every equal-length pairing.
Step 3: cheap heuristic score so only plausible pairs go on to the LLM judge.
"""
import json
import random
import re
import sys
from collections import defaultdict
from itertools import product

from nltk.corpus import brown
from PIL import ImageFont

MIN_WORDS, MAX_WORDS = 3, 6
MIN_CHARS, MAX_CHARS = 12, 30
N_OUT = int(sys.argv[1]) if len(sys.argv) > 1 else 900
random.seed(7)

CLAUSE_BREAK = {",", ";", ":", "--", "``", "''", "(", ")"}
END_PUNCT = {".", "?", "!", ";", ",", "--", ":"}
SUBJ = {"i", "you", "he", "she", "we", "they", "it"}
NEG = {"not", "never", "no", "nothing", "nobody", "hardly", "neither", "without"}
LINE2_OPENERS = {"but", "and", "yet", "so", "or", "because", "though", "while",
                 "although", "now", "still", "then", "instead", "if", "when", "until"}
LINE1_CONNS = ["but", "and", "yet", "so", "or", "for", "nor", "while", "since",
               "though", "because", "until", "unless", "although", "if", "when",
               "that", "whom", "who"]

FONT = ImageFont.truetype("/usr/share/fonts/opentype/inter/Inter-Regular.otf", 32)


def px(s):
    return FONT.getlength(s)


def base(tag):
    return tag.split("-")[0]


def is_verbish(tag):
    t = base(tag)
    return any(p.startswith(("VB", "BE", "HV", "DO", "MD")) for p in t.split("+"))


def is_noun(tag):
    return base(tag) == "NN"


def is_premod(tag):
    return base(tag) in {"JJ", "JJR", "JJS", "JJT", "VBG", "VBN", "NN", "QL"}


def clean(words):
    s = " ".join(words)
    return re.sub(r"\s+", " ", s).strip()


def subject_of(words):
    for w in words:
        root = re.split(r"['’]", w.lower())[0]
        if root in SUBJ:
            return root
    return None


def has_neg(words):
    return any(w.lower() in NEG or w.lower().endswith("n't") for w in words)


def tense(tags):
    for t in tags:
        b = base(t)
        if any(p in {"VBD", "BED", "BEDZ", "HVD", "DOD"} for p in b.replace("*", "").split("+")):
            return "past"
        if is_verbish(t):
            return "pres"
    return None


def mine_frames():
    """Return frames: dict(lead, np, rest, kind) keyed by lead text."""
    frames = {}
    for sent in brown.tagged_sents():
        n = len(sent)
        starts = [0] + [i + 1 for i, (w, _) in enumerate(sent) if w in CLAUSE_BREAK]
        for s in starts:
            # find the first 'a/an' noun phrase in this clause
            for i in range(s + MIN_WORDS, min(s + MAX_WORDS, n - 1) + 1):
                w, t = sent[i]
                if w in CLAUSE_BREAK or w in END_PUNCT:
                    break
                if base(t) != "AT" or w.lower() not in {"a", "an"}:
                    continue
                j = i + 1
                while j < n and is_premod(sent[j][1]):
                    j += 1
                if j == i + 1 or not is_noun(sent[j - 1][1]) or j - i > 4:
                    break
                lead_tok = sent[s:i]
                lw = [x for x, _ in lead_tok]
                lt = [y for _, y in lead_tok]
                if not all(re.fullmatch(r"[A-Za-z][A-Za-z'’]*", x) for x in lw):
                    break
                if any(base(y) in {"NP", "NPS", "CD", "FW", "NR"} or "NP" in y.split("-")[0].split("+")
                       for y in lt):
                    break
                if not any(is_verbish(y) for y in lt) or subject_of(lw) is None:
                    break
                lead = clean(lw)
                if not (MIN_CHARS <= len(lead) <= MAX_CHARS):
                    break
                # what follows the noun phrase?
                rest = []
                k = j
                while k < n and sent[k][0] not in END_PUNCT and sent[k][0] not in CLAUSE_BREAK:
                    rest.append(sent[k])
                    k += 1
                rw = [x for x, _ in rest]
                if rest and not all(re.fullmatch(r"[A-Za-z][A-Za-z'’]*", x) for x in rw):
                    break
                if not rest:
                    kind = "end"            # slot closes the clause
                elif (2 <= len(rest) <= 5 and base(rest[0][1]).split("+")[0] in
                      {"PPSS", "PPS", "WPS", "WDT", "WPO", "CS", "TO", "RB", "WRB"}
                      and not any(base(y) in {"NP", "CD"} for _, y in rest)):
                    kind = "rest"           # slot is followed by a short continuation
                else:
                    break
                lead = lead[0].lower() + lead[1:] if lw[0] != "I" and not lw[0].startswith("I'") else lead
                key = (lead.lower(), kind, clean(rw).lower())
                frames.setdefault(key, dict(
                    lead=lead, np=clean(x for x, _ in sent[i:j]), rest=clean(rw), kind=kind,
                    subj=subject_of(lw), neg=has_neg(lw), tense=tense(lt),
                    opener=lw[0].lower() in LINE2_OPENERS, words=[x.lower() for x in lw]))
                break
    return list(frames.values())


def compatible_subjects(a, b):
    return a == b or {a, b} == {"i", "you"}


def score(f1, f2):
    """Cheap plausibility score for line1=f1, line2=f2."""
    s = 0.0
    if f1["neg"] != f2["neg"]:
        s += 2.0                      # contrast: 'not X' / 'X'
    if f2["opener"]:
        s += 1.5                      # line 2 opens with but/and/yet...
    if f1["opener"]:
        s -= 1.5                      # line 1 shouldn't open mid-thought
    if f1["tense"] == f2["tense"]:
        s += 1.0
    if f1["subj"] == f2["subj"]:
        s += 0.5
    shared = len(set(f1["words"]) & set(f2["words"]))
    union = len(set(f1["words"]) | set(f2["words"]))
    jac = shared / union
    if jac > 0.6:
        s -= 3.0                      # near-duplicates are boring
    elif jac > 0.0:
        s += 0.5                      # a little echo is nice
    s += len(f1["lead"]) / 30         # longer matches are more impressive
    return s


def cap(s):
    return s[0].upper() + s[1:]


def main():
    frames = mine_frames()
    by_len = defaultdict(list)
    for f in frames:
        by_len[len(f["lead"])].append(f)
    print(f"frames: {len(frames)}  (end={sum(f['kind']=='end' for f in frames)}, "
          f"rest={sum(f['kind']=='rest' for f in frames)})", file=sys.stderr)

    cands = []
    n_pairs = 0
    for L, group in sorted(by_len.items()):
        for f1, f2 in product(group, group):
            if f1 is f2 or f1["kind"] != "end":
                continue
            if f1["lead"].lower() == f2["lead"].lower():
                continue
            n_pairs += 1
            if not compatible_subjects(f1["subj"], f2["subj"]):
                continue
            sc = score(f1, f2)
            if f2["kind"] == "end":
                l1, l2, tail = f"{cap(f1['lead'])} ___,", f"{f2['lead']} ___.", ""
                conn_px = 0.0
            else:
                rest = f2["rest"].split()
                c2, tail = rest[0], " ".join(rest[1:]) + "."
                opts = [c for c in LINE1_CONNS if len(c) == len(c2) and c != c2.lower()]
                if not opts:
                    continue
                c1 = opts[0]
                l1, l2 = f"{cap(f1['lead'])} ___ {c1}", f"{f2['lead']} ___ {c2}"
                conn_px = abs(px(" " + c1) - px(" " + c2))
                sc += 1.0                 # three-line form has a punchline
            lead_px = abs(px(cap(f1["lead"]) + " ") - px(f2["lead"] + " "))
            cands.append(dict(score=round(sc + random.random() * 0.3, 3), chars=L,
                              line1=l1, line2=l2, tail=tail,
                              lead_px=round(lead_px, 1), conn_px=round(conn_px, 1),
                              np1=f1["np"], np2=f2["np"],
                              k1=f1["lead"].lower(), k2=f2["lead"].lower()))
    print(f"equal-length ordered pairs tried: {n_pairs:,}; "
          f"subject-compatible candidates: {len(cands):,}", file=sys.stderr)

    # keep the best, but don't let any one lead-in dominate
    cands.sort(key=lambda c: (-c["score"], c["lead_px"]))
    used = defaultdict(int)
    out = []
    for c in cands:
        if used[c["k1"]] >= 2 or used[c["k2"]] >= 2:
            continue
        used[c["k1"]] += 1
        used[c["k2"]] += 1
        out.append(c)
        if len(out) >= N_OUT:
            break
    random.shuffle(out)
    for i, c in enumerate(out):
        c["id"] = i
        del c["k1"], c["k2"]
    json.dump(out, open("candidates.json", "w"), indent=1)
    print(f"wrote {len(out)} candidates", file=sys.stderr)


if __name__ == "__main__":
    main()
