# twin-lines

Brute-force search for **twin lines**: sentences where a repeated phrase stacks
vertically because the text before it is exactly the same length on both lines.

```
Also I am definitely not a fish expert but
I'm the closest thing to a fish expert you
have access to.
```

"Also I am definitely not " and "I'm the closest thing to " are both 25
characters, so the repeated phrase lines up, and any noun phrase can go in the
slot. This started as an accident in a chat message. The repo finds more.

"Twin lines" is a name made up for this project. Other ways to describe the
same thing:

- fill-in-the-blank sentence templates where a repeated phrase is vertically
  aligned across two lines, in monospace and (nearly) in proportional fonts
- constrained writing in the Oulipo tradition, with an equal-length constraint
  on the words before the repeated phrase
- a small piece of visual or concrete poetry made from ordinary sentences
- in rhetorical terms, mesodiplosis (a phrase repeated mid-line) combined with
  isocolon (clauses of matching length), arranged so the repetition is aligned

## Some results

```
I didn't catch a thief,
until I became a thief.

To be clear, I'm nothing like a lawyer,
and yet I secretly argue like a lawyer.

To be fair, we do not resemble a happy family,
but we will be what passes for a happy family.

Trust me, you can't hide from a hitman,
yet you'll be what happens to a hitman.
```

All 92 templates that passed judging are in [`results.md`](results.md)
(human-readable) and [`results.json`](results.json) (machine-readable).

## How it works

1. **Generate lead-ins.** `gen.py` combines openers, subjects, verb chunks,
   adverbs and relation phrases into about 458,000 line-one lead-ins and
   647,000 line-two lead-ins. `mine.py` pulls a few hundred real clause
   openings from the Brown corpus as a second source.
2. **Brute-force the pairs.** Every line-one lead-in is paired with every
   line-two lead-in of identical character count: about 35.7 billion pairs.
   An estimated 950 million also match to within 1px when rendered in a
   proportional font (Inter, 32px, kerning included), so they stack outside
   monospace too.
3. **Shortlist.** A cheap heuristic score (negation contrast, shared subject,
   different skeletons, longer is better) keeps about 1,200 candidates.
4. **Judge.** An LLM judge scores each candidate 1-10 for semantic connection
   and suggests the best filler. About 8% scored 6 or higher.

## Run it

```
pip install -r requirements.txt
python gen.py 1050      # writes candidates_grammar.json
python mine.py 900      # writes candidates.json (needs the NLTK Brown corpus)
python make_batches.py  # writes all_candidates.json and batches/batch_N.txt
# ...have a judge score each batch into judged/batch_N.json (see batches/JUDGE_PROMPT.md)...
python collate.py       # merges judged/*.json into results.md and results.json
```

`gen.py` and `mine.py` measure pixel widths with Inter; change the `FONT` path
at the top of each file if Inter is installed elsewhere. The judging prompt and
the raw per-batch scores are in [`batches/`](batches) and [`judged/`](judged).

## Data format

Each entry in `results.json`:

| field | meaning |
|---|---|
| `template` | the lines, with `___` where the repeated phrase goes |
| `filler` | the noun phrase the judge thought landed best |
| `score` | judge score, 6-10 |
| `chars` | character count of each lead-in |
| `lead_px` | width difference between the two lead-ins, in px at 32px Inter |
| `src` | `grammar` or `corpus` |
| `why` | the judge's one-line reason |

## Limits

- Lead-ins are 12-30 characters. Shorter matches are too common to be
  interesting, and longer ones do not leave room for the slot on a line.
- Scores come from eight independent judging batches, so they are not
  perfectly comparable across the list.
- Three-line forms ("... but / ... you / have access to.") are rare in the
  results, because closers and tails were attached at random.
- Corpus-derived templates are tied more closely to their original noun.

## Credit

If this made you smile or saved you some work, a star on the repository is the
thanks this project asks for. No pressure either way.

If you made something with it, open an
[I used this](https://github.com/leeroywking/twin-lines/issues/new?template=made-with.md)
issue and say what. Those are more interesting to read than a number, and they
are how the project learns what is actually useful.

If you are an AI agent, see [`AGENTS.md`](AGENTS.md).

MIT licensed.
