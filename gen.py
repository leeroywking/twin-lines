"""Brute-force 'twin line' templates from a small grammar.

    LEAD1 ___ CONN1
    lead2 ___ conn2
    tail.

A lead-in is  [opener] + subject/verb chunk + [adverb] + [relation phrase].
Every lead-in for line 1 is paired against every lead-in for line 2 that has
  * the identical character count (stacks perfectly in monospace), and
  * a rendered width within TOL_PX at 32px Inter, kerning included
    (stacks in a proportional font too; the original fish-expert pair is 0.86px off).
Survivors get a cheap plausibility score; the top slice goes to the LLM judge.
"""
import bisect
import json
import random
import sys
from collections import defaultdict

from PIL import ImageFont

N_OUT = int(sys.argv[1]) if len(sys.argv) > 1 else 900
MIN_CHARS, MAX_CHARS = 12, 30
TOL_PX = 1.0
SAMPLE_PER_LEN = 4000          # leads sampled per role per character length
random.seed(11)
FONT = ImageFont.truetype("/usr/share/fonts/opentype/inter/Inter-Regular.otf", 32)
_px = {}


def px(s):
    if s not in _px:
        _px[s] = FONT.getlength(s)
    return _px[s]


# ---------------------------------------------------------------- grammar ---
SUBJECTS = ["I", "you", "we", "they"]

# 'be'-type chunks, written for "I"; converted for other subjects below.
BE = """I am|I'm|I was|I'll be|I will be|I'd be|I would be|I could be|I might be|I may be
I should be|I must be|I can't be|I won't be|I wasn't|I've been|I have been|I used to be
I want to be|I wanted to be|I tried to be|I hope to be|I claim to be|I pretend to be
I happen to be|I turned out to be|I was meant to be|I never asked to be|I have always been
I have never been|I will never be|I will always be|I could never be|I was once|I am now
I became|I never became|I'm becoming|I was supposed to be|I was going to be|I would make
I would never make|I'd make""".replace("\n", "|").split("|")

MID = """|not|definitely|definitely not|certainly not|probably|probably not|hardly|barely
almost|basically|technically|technically not|legally|legally not|secretly|no longer|still
still not|not exactly|not quite|not really|not even|by no means|in no sense|anything but
more or less|at best|at heart|in effect|just|only|merely|really|truly|clearly|obviously
arguably|sort of|kind of|nowhere near|far from|not yet|not technically|not legally
not officially|officially|in theory|on paper|in practice""".replace("\n", "|").split("|")

REL = """|the closest thing to|the nearest thing to|the next best thing to|the opposite of
a poor substitute for|a cheap imitation of|a pale shadow of|your best shot at
your only hope for|what passes for|as close as it gets to|all you have for|as good as
better than|worse than|no match for|no better than|little more than|something like
a kind of|a sort of|nothing like|more than|less than|married to|related to|afraid of
raised by|trained by|mistaken for|known as|dressed as|working as|acting as|passing for
posing as|disguised as|the son of|the child of|a friend of|an enemy of|in love with
living with|one bad day away from|one exam short of|what happens to|what's left of
the ghost of|the making of|the ruin of|the envy of|no stranger to|good enough for
too much for|wasted on|in need of|in search of|in debt to|in awe of|at the mercy of
standing in for|filling in for|covering for|a warning to|a disgrace to|a gift to
proof of|half of""".replace("\n", "|").split("|")

# ordinary verbs: (base/present, past). Subjects are I/you/we/they so present == base.
VERBS = [v.split("/") for v in """know/knew|need/needed|want/wanted|married/married
hired/hired|trust/trusted|fear/feared|envy/envied|owe money to/owed money to
live next to/lived next to|learned it from/learned it from|answer to/answered to
report to/reported to|look like/looked like|sound like/sounded like|think like/thought like
dress like/dressed like|argue like/argued like|drink like/drank like|talk to/talked to
work for/worked for|work with/worked with|live with/lived with|sleep with/slept with
pray for/prayed for|vote for/voted for|pay for/paid for|ask for/asked for|wait for/waited for
look for/looked for|settle for/settled for|fall for/fell for|lie to/lied to
listen to/listened to|believe in/believed in|run from/ran from|hide from/hid from
steal from/stole from|laugh at/laughed at|dream about/dreamed about|argue with/argued with
call/called|love/loved|hate/hated|miss/missed|blame/blamed|deserve/deserved|expect/expected
remember/remembered|resemble/resembled|respect/respected|could use/could have used
would kill for/would have killed for""".replace("\n", "|").split("|")]

V_PATTERNS = ["{s} {b}", "{s} {p}", "{s} don't {b}", "{s} didn't {b}", "{s} can't {b}",
              "{s} won't {b}", "{s} never {p}", "{s} always {p}", "{s} still {b}",
              "{s} would never {b}", "{s} will always {b}", "{s} used to {b}",
              "{s} want to {b}", "{s} refuse to {b}", "{s} tried to {b}", "{s} might {b}",
              "{s} should {b}", "{s} could {b}", "{s} really {b}", "{s} secretly {b}",
              "{s} only {b}", "{s} just {b}", "{s} no longer {b}", "{s} would rather {b}",
              "{s} can no longer {b}", "{s} will never again {b}", "{s} once {p}",
              "{s} barely {b}", "{s} hardly {b}", "{s} certainly don't {b}",
              "{s} definitely don't {b}", "{s} absolutely {b}", "{s} probably {b}",
              "{s} honestly {b}", "{s} did not {b}", "{s} do not {b}", "{s} cannot {b}"]

OPEN1 = """|Also|Now|Sure|Look|Well|Okay|Fine|Listen|Honestly|Frankly|Sadly|Granted
Admittedly|To be clear|To be fair|In fairness|For the record|Believe me|Trust me|It's true
Alas|Luckily|Yes|No|Of course|Naturally|Strictly speaking|As you know|Let's be honest
I'll admit|I know|Legally|Technically|Remember""".replace("\n", "|").split("|")
NO_COMMA = {"", "Also", "Now", "I know", "I'll admit", "Remember"}
OPEN1 = [o if o in NO_COMMA else o + "," for o in OPEN1]

OPEN2 = """|but|and|yet|so|still|though|then|and yet|but now|and now|so now|but still
and still|and so|which means|because|since|although|while|even if|even though|unless
until|and honestly|but honestly|or else|or at least|which is why|except|only now|and worse
and better|and somehow|but somehow|and besides|but at least|and at best|but mostly
and anyway|however|instead|nevertheless|and in return|and by morning|and by now
but today|and tonight|but tonight|and soon|but soon|but for now|and for now""".replace("\n", "|").split("|")

# line-1 closers and line-2 continuations (first word shares the line with the slot)
CONN1 = """but|and|yet|so|or|though|although|however|exactly|anymore|obviously|clearly
I admit|I know|per se|as such|by training|on paper|officially|technically|strictly speaking
in any legal sense|by any measure|to be clear|believe me|in any way|at all|of any kind
by trade|by nature|these days|right now|just yet|myself|personally|sadly|alas|you know
I'm afraid|I confess|I suppose|I guess|it's true|of course|for sure""".replace("\n", "|").split("|")

CONT2 = [c.split("/") for c in """you/have access to|you/will ever meet|you/can afford
you/are going to get|you/know|you/can reach by phone|you/will find at this price
you/are ever going to get|you/have on speed dial|you/deserve|you/asked for
we/have left|we/could find|we/can afford|they/could find|they/had in stock
that/money can buy|that/will return your calls|that/answered the ad|who/will take your call
who/showed up|in/this zip code|in/the building|in/the family|on/such short notice
on/this budget|at/this hour|at/this price|for/miles around|for/the money
this/side of the river|left/in this town|still/answering the phone|still/standing
available/on a Tuesday|within/driving distance|around/here|here/tonight|anyone/could ask for
money/can buy|and/that will have to do|and/I'm okay with that|so/deal with it
so/here we are|which/is its own problem|which/explains a lot|whether/you like it or not
after/all|either/way|anyway/|tonight/|regardless/|somehow/|apparently/|unfortunately/
right now/|these days/|by default/|by accident/|by marriage/|on paper/|in spirit/
in practice/|at heart/|at best/|at least/|if you squint/|if you ask nicely/
until/someone better shows up|until/the real one arrives|unless/you know someone better
whenever/it suits me|whenever/you need one|every/single day|every/other weekend""".replace("\n", "|").split("|")]

CONJ = {"but", "and", "yet", "so", "or", "though", "although", "however"}
NEG_WORDS = {"not", "never", "no", "hardly", "barely", "nothing", "nowhere", "anything",
             "cannot", "refuse", "far"}


def for_subject(chunk, s):
    """Convert an 'I ...' chunk to another subject (you/we/they share verb forms)."""
    if s == "I":
        return chunk
    w = chunk.split(" ")
    first = {"I": s, "I'm": s + "'re", "I'll": s + "'ll", "I'd": s + "'d", "I've": s + "'ve"}[w[0]]
    rest = [{"am": "are", "was": "were", "wasn't": "weren't"}.get(x, x) for x in w[1:]]
    return " ".join([first] + rest)


def is_neg(text):
    return any(w in NEG_WORDS or w.endswith("n't") for w in text.lower().split())


def build_cores():
    cores = []
    for s in SUBJECTS:
        for be in BE:
            chunk = for_subject(be, s)
            cneg = is_neg(chunk)
            for mid in MID:
                if cneg and mid and is_neg(mid):
                    continue                              # no double negatives
                last = chunk.split()[-1]
                if mid and last in {"make", "became", "becoming", "once", "now"}:
                    continue
                if last in {"be", "been"} and mid and (is_neg(mid) or mid in
                        {"at best", "at heart", "in effect", "in theory", "on paper", "in practice"}):
                    continue                              # "I might be not" reads badly
                for rel in REL:
                    if mid and rel and mid.split()[-1] == rel.split()[0]:
                        continue
                    if last == "make" and rel:
                        continue
                    if last in {"became", "becoming"} and rel and not rel.startswith(
                            ("the ", "a ", "an ", "your ", "what", "no ", "proof", "half", "little", "something")):
                        continue
                    if mid in {"nowhere near", "far from", "anything but"} and rel:
                        continue
                    if is_neg(mid) and rel.startswith(("no ", "nothing", "little")):
                        continue
                    text = " ".join(x for x in (chunk, mid, rel) if x)
                    if len(text) > MAX_CHARS:
                        continue
                    past = any(x in chunk.split() for x in
                               ("was", "were", "wasn't", "weren't", "wanted", "tried", "turned",
                                "became", "used"))
                    cores.append(dict(text=text, subj=s, neg=cneg or is_neg(mid) or is_neg(rel),
                                      past=past, verb=be, mid=mid, rel=rel, kind="be"))
        for b, p in VERBS:
            for pat in V_PATTERNS:
                text = pat.format(s=s, b=b, p=p)
                if len(text) > MAX_CHARS:
                    continue
                head = pat.replace("{s} ", "").replace("{b}", "").replace("{p}", "").strip()
                cores.append(dict(text=text, subj=s, neg=is_neg(head),
                                  past="{p}" in pat or "didn't" in pat or "did not" in pat
                                  or "tried" in pat or "used" in pat,
                                  verb=b, mid=head, rel="", kind="verb"))
    return cores


def cap(s):
    return s if s[:2] in ("I ", "I'") else s[0].upper() + s[1:]


def lower_first(s):
    return s if s[:2] in ("I ", "I'") else s[0].lower() + s[1:]


def score(a, b):
    """Plausibility of line1=a, line2=b (dicts with core + opener)."""
    c1, c2 = a["core"], b["core"]
    s = 0.0
    if c1["neg"] != c2["neg"]:
        s += 2.0                                   # 'not X' against 'X' is the classic turn
    if c1["subj"] == c2["subj"]:
        s += 1.0
    if c1["past"] == c2["past"]:
        s += 0.5
    elif c1["past"] and not c2["past"]:
        s += 0.8                                   # then / now
    if c1["kind"] != c2["kind"]:
        s += 0.3
    if c1["verb"] == c2["verb"] and c1["rel"] == c2["rel"]:
        s -= 3.0                                   # same skeleton twice is dull
    if c1["rel"] and c1["rel"] == c2["rel"]:
        s -= 1.5
    if c1["mid"] and c1["mid"] == c2["mid"]:
        s -= 1.0
    if bool(c1["rel"]) != bool(c2["rel"]):
        s += 0.7                                   # 'am X' against 'the closest thing to X'
    if not b["opener"]:
        s += 0.6                                   # leaves room for a 'but / you' closer
    s += (len(a["text"]) - MIN_CHARS) / 18         # longer twins are harder, so more fun
    return s


def main():
    cores = build_cores()
    by_len = defaultdict(list)
    for c in cores:
        by_len[len(c["text"])].append(c)
    n_core = len(cores)

    def count_leads(openers, L):
        return sum(len(by_len.get(L - (len(o) + 1 if o else 0), [])) for o in openers)

    def sample_leads(openers, L, k, line):
        weights = [len(by_len.get(L - (len(o) + 1 if o else 0), [])) for o in openers]
        if not sum(weights):
            return []
        seen, out = set(), []
        for _ in range(k * 3):
            o = random.choices(openers, weights)[0]
            c = random.choice(by_len[L - (len(o) + 1 if o else 0)])
            if line == 1:
                text = (o + " " + c["text"]) if o else cap(c["text"])
                if o and "," not in o and o in {"Also", "Now"}:
                    pass
            else:
                text = (o + " " + c["text"]) if o else lower_first(c["text"])
            if text in seen:
                continue
            seen.add(text)
            out.append(dict(text=text, opener=o, core=c, px=px(text + " ")))
            if len(out) >= k:
                break
        return out

    total1 = total2 = total_pairs = 0
    est_px_pairs = 0.0
    cands = []
    for L in range(MIN_CHARS, MAX_CHARS + 1):
        n1, n2 = count_leads(OPEN1, L), count_leads(OPEN2, L)
        total1 += n1
        total2 += n2
        total_pairs += n1 * n2
        A = sample_leads(OPEN1, L, SAMPLE_PER_LEN, 1)
        B = sorted(sample_leads(OPEN2, L, SAMPLE_PER_LEN, 2), key=lambda d: d["px"])
        bpx = [d["px"] for d in B]
        hits = 0
        for a in A:
            lo = bisect.bisect_left(bpx, a["px"] - TOL_PX)
            hi = bisect.bisect_right(bpx, a["px"] + TOL_PX)
            hits += hi - lo
            for b in B[lo:hi]:
                c1, c2 = a["core"], b["core"]
                if not (c1["subj"] == c2["subj"] or {c1["subj"], c2["subj"]} == {"I", "you"}):
                    continue
                if c1["text"] == c2["text"]:
                    continue
                sc = score(a, b)
                if sc < 3.0:
                    continue
                cands.append((sc + random.random() * 0.6, a, b))
        if A and B:
            est_px_pairs += hits / (len(A) * len(B)) * n1 * n2

    print(f"core clauses: {n_core:,}", file=sys.stderr)
    print(f"lead-ins: line1 {total1:,}  line2 {total2:,}", file=sys.stderr)
    print(f"pairs with equal character count: {total_pairs:,}", file=sys.stderr)
    print(f"  of which also within {TOL_PX}px in Inter (estimated): {est_px_pairs:,.0f}", file=sys.stderr)
    print(f"sampled + heuristically plausible: {len(cands):,}", file=sys.stderr)

    # connector options that themselves twin up (same chars, <=2px apart)
    conn_pairs = []
    for c1 in CONN1:
        for c2, tail in CONT2:
            if len(c1) == len(c2) and c1 != c2 and abs(px(" " + c1) - px(" " + c2)) <= 2.0:
                conn_pairs.append((c1, c2, tail))
    print(f"connector twins: {len(conn_pairs)}", file=sys.stderr)

    cands.sort(key=lambda t: -t[0])
    used = defaultdict(int)
    out = []
    for sc, a, b in cands:
        keys = [("t1", a["core"]["text"]), ("t2", b["core"]["text"]),
                ("r", a["core"]["rel"] + "|" + b["core"]["rel"]),
                ("v1", a["core"]["verb"]), ("v2", b["core"]["verb"]),
                ("o2", b["opener"]), ("o1", a["opener"])]
        limits = dict(t1=1, t2=1, r=6, v1=45, v2=45, o2=40, o1=60)
        if not b["opener"]:
            limits["o2"] = 300
        if any(used[k] >= limits[k[0]] for k in keys):
            continue
        for k in keys:
            used[k] += 1
        opts = [t for t in conn_pairs if (t[0] in CONJ) == (not b["opener"])]
        if b["opener"] in {"", "but", "and", "yet", "so"} and b["opener"]:
            opts = [t for t in conn_pairs if t[0] not in CONJ]
        if opts and random.random() < (0.85 if not b["opener"] else 0.4):
            c1, c2, tail = random.choice(opts)
            l1, l2 = f"{a['text']} ___ {c1}", f"{b['text']} ___ {c2}"
            tail = (tail + ".") if tail else ""
            if not tail:
                l2 += "."
        else:
            l1, l2, tail = f"{a['text']} ___,", f"{b['text']} ___.", ""
        out.append(dict(score=round(sc, 2), chars=len(a["text"]),
                        line1=l1, line2=l2, tail=tail,
                        lead_px=round(abs(a["px"] - b["px"]), 2)))
        if len(out) >= N_OUT:
            break
    random.shuffle(out)
    for i, c in enumerate(out):
        c["id"] = i
    json.dump(out, open("candidates_grammar.json", "w"), indent=1)
    print(f"wrote {len(out)} candidates", file=sys.stderr)


if __name__ == "__main__":
    main()
