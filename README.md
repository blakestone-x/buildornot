# buildornot

Should you build this side project? One command gives you **BUILD**, **MAYBE** or **DON'T BUILD**, the reasons, and the prior art it found.

```
$ buildornot "A command line tool that converts Markdown files to PDF" --for "developers writing docs" --no-save

  DON'T BUILD  (leaning)
  score 0.31; BUILD at 0.60 or more, DON'T BUILD at 0.42 or less

  A command line tool that converts Markdown files to PDF
  for: developers writing docs

  For:
    + Feasibility (5/5): Fits that budget easily, with room to spare
  Against:
    - Already exists: alanshaw/markdown-pdf (2880 stars)
    - Pain (2/5): A minor irritation with almost no cost
    - Reach (1/5): No way to reach them is apparent

  Searched GitHub and Hacker News for: "markdown pdf", "markdown"
    89% likely same job  alanshaw/markdown-pdf (2880 stars)  https://github.com/alanshaw/markdown-pdf
  note: no --builder given: assumed one experienced developer, evenings for a month, no audience
```

## Try it

Python 3.10+, no dependencies. From a checkout, try the scoring rules **without a key or network**:

```bash
python buildornot.py --replay examples/replay.json
```

The [synthetic example](examples/replay.json) scores **MAYBE (0.57)**. An established
alternative does the same job. In a copy, change `overlap_0.noul` from `0.9` to
`0.4` and run `python buildornot.py --replay COPY.json --what-if`: the 0.08
penalty disappears, giving **BUILD (0.65)**.

To judge a new idea you need a [TypeSafe](https://typesafe.ai) API key.

```bash
export TYPESAFE_API_KEY=your-key       # PowerShell: $env:TYPESAFE_API_KEY = "your-key"
uvx --from git+https://github.com/blakestone-x/buildornot buildornot "your idea"
```

To keep it around, `pipx install git+https://github.com/blakestone-x/buildornot`, or clone the repo and run `python buildornot.py`. Instead of the environment variable you can put the line `TYPESAFE_API_KEY=your-key` in `~/.buildornot/.env` or in a `.env` file in the folder you run it from (see `.env.example`).

## Use

```bash
buildornot "your idea, in a sentence or two" --for "who it's for" --builder "your skills, time, audience"
```

A verdict on a one-line idea with no context is mostly a verdict on the wording. `--for` and `--builder` are optional, but they drive half the judgments, and the output says what it assumed when you leave them out.

| Option | What it does |
| --- | --- |
| `--for` | Who it's for and the use case. |
| `--builder` | Your skills, time and any audience you already have. |
| `--md` | Markdown for one Discord message. Long reports are marked as shortened; oversized links may appear as titles only. |
| `--json` | Everything, including every raw Jev answer. |
| `--search` | Set your own prior-art query. Omit this flag for automatic selection. A blank value stops the run before any requests or saves. |
| `--no-save` | Don't save the run. |

Each run is saved as a new file in `~/.buildornot/runs/` (set `BUILDORNOT_HOME` to move it), including your idea text. If saving fails, the verdict still prints and the command exits successfully, but a warning on stderr tells you the run wasn’t saved. When a write fails, Buildornot tries to remove only the incomplete file it created. Use `--json` and keep stdout if you need a separate replayable copy.

HTTP failure diagnostics show the source/status without copying the upstream
error body. A Jev response without answers is reported without echoing its
contents. This does not redact the idea, audience or other successful run data;
review those before sharing Markdown or JSON.

A run usually uses a few thousand Jev input tokens. The JSON `input_tokens`
counts tokens reported by Jev, including a search-term response that had to be
discarded. It does not estimate unreported usage or retries and is not a bill.
Each run makes up to two GitHub searches, and unauthenticated GitHub search allows 10 a minute, so set `GITHUB_TOKEN` if you run it a lot. Only public repositories are searched either way.

## Revisit saved ideas offline

```bash
buildornot --history
buildornot --history --json
buildornot --history --filter "meal planner" --limit 1
buildornot --history --limit 50 --json
buildornot --history --verdict build --filter "meal planner" --limit 3
```

See recent verdicts without a key, a network call, or a new judgment. History shows up to ten by
default. Use `--limit N` with a positive integer to see fewer or more. Runs are sorted by
the timestamp in their filenames, so editing an older outcome won't move it to the top.
New filenames include subsecond timestamps so two runs saved within one second sort by time,
not by the request hash. Older second-only filenames still work with history and `--replay-saved`;
they sort after precise filenames within the same second. When timestamps tie, the request hash
and collision suffix break ties deterministically, but cannot recover exact order. Wall-clock
adjustments can also affect the order. JSON output
includes only the filename, idea text, original verdict, strength and composite score. It still
contains your ideas. History accepts the same UTF-8 and BOM-marked UTF-16
encodings as replay. Invalid run files are skipped with a warning on stderr.
To order new receipts across time-zone changes or a repeated daylight-saving hour,
use `buildornot --history --utc-only`. New saves record `saved_at_utc` from the
same clock sample as their filename. This option sorts by that UTC timestamp
before grouping or applying the limit and includes it in text and JSON.
Receipts without a valid UTC timestamp are excluded and counted on stderr; no
legacy offset is inferred. Default history keeps its original filename order
and output fields. Old filenames still replay. The timestamp is stored only
in the on-disk receipt, not in normal live or replay JSON output. It is local
clock metadata, not part of the evidence checksum or proof of when a run occurred.

History and `--replay --compare` both reject scores outside −0.08 to 1.00. The overlap penalty
can push a valid score slightly below zero. Invalid scores don’t count toward the history limit.
History skips runs with a mismatched evidence checksum so an edited idea won't inherit the old
verdict. Outcome edits and older files without a checksum still appear.

To find an older idea, use `--filter TEXT` with `--history` (optionally `--json`). The limit applies to
the newest matches, even if none appear in the unfiltered list. It looks for a literal, case-insensitive
substring in the idea only, not the builder profile, answers or outcome. As when saving an idea,
repeated spaces, tabs and line breaks count as one space. Equivalent Unicode spellings
(such as é typed as one character or as e plus a combining accent) match without stripping accents.

Use `--verdict build`, `--verdict maybe` or `--verdict dont-build` to see only runs with that
original decision. The last example returns the three newest meal planner ideas marked BUILD,
even if newer runs were MAYBE. Both filters apply before the limit, without rescoring.

To follow up on projects you decided to build, try
`buildornot --history --verdict build --needs-outcome`. This filters before the limit and
works with `--filter` and `--json`. Missing, null, blank or empty list/object outcomes count
as unrecorded, as do nonfinite numeric placeholders from older receipts. Use
`null` for an unknown outcome. A recorded `false` or `0` counts as an answer. History never prints the outcome
or edits your files.

If you revisit ideas, use `buildornot --history --latest-per-idea --verdict build --needs-outcome`.
It checks only the newest valid run for each idea before filtering verdicts and outcomes, then
applies the limit. A later MAYBE or a recorded outcome on the latest run keeps an older BUILD
off this list. Grouping uses the full idea text with the same normalization as `--filter`,
even if the builder or audience changed. Omit `--latest-per-idea` to see individual runs.

To review the same idea for a particular audience, add `--audience TEXT`:

```sh
buildornot --history --audience "first-year students" --latest-per-idea --limit 5
```

It searches the recorded `--for` audience/use case with the same matching rules
as `--filter`. Runs without a stated audience do not match. The audience filter
applies before grouping and the limit, so a newer run for a different audience
doesn't hide an older match. Within the chosen audience, the newest matching
run still determines the verdict/outcome filters. Neither text nor JSON output
adds the recorded audience.

To find MAYBEs worth another prior-art search, try
`buildornot --history --latest-per-idea --verdict maybe --needs-search`.
This lists runs marked `partial`, `failed` or `not run`, not runs with missing or unknown
search status. A newer complete search hides an older failure with `--latest-per-idea`.
The filter applies before the limit. Neither history nor replay runs a new search.

To rescore a run, copy its filename from history (the `file` field in JSON):

```sh
buildornot --replay-saved 20260101-120000-1234abcd.json --compare
```

`--replay-saved NAME` looks only in your configured runs directory, never in
the current directory. It accepts a run filename, not a path or symlink.
For a separate copy, use `buildornot --replay FILE`. Both modes support
`--json`, `--compare` and `--what-if`.

Unlike history, replay applies the **current** decision rules to
the original answers, alternatives and search status. It never searches again,
calls Jev, saves a run or changes your outcome. Use a full run file, not
a history summary. Older files without `search_status`, `request.state` (idea
and prior art) or the required `response.answers` cannot be replayed.
Both new judgments and replays accept sparse score probabilities. If the
reported levels add up to more than 100% (allowing for rounding to three
decimal places), the tool stops instead of issuing a verdict.
The result includes your idea and reasons, but not raw responses or links:
the stored alternatives omit URLs.

Use `buildornot --replay FILE --compare` to see whether the verdict changed
and by how much the score moved (replay minus saved). With `--json`, the
extra `comparison` object contains `saved_verdict`, `saved_composite`,
`verdict_changed` and `score_delta`. The checksum **does not verify** saved
outputs. For a what-if comparison, edit the answers in a copy, leave the
saved verdict and score alone, and add `--what-if`. Omit `--compare` for
evidence-only files like the synthetic example.

Use `--replay -` to read one full JSON run (up to 16 MiB of input bytes) from
standard input. For larger runs, use `--replay FILE`. Replay accepts UTF-8
(with or without a byte-order mark) and UTF-16 with a byte-order mark. The
same evidence checks apply regardless of encoding. With `jq`, you can change the
synthetic example’s overlap without saving an edited copy:

```bash
jq '.response.answers.overlap_0.noul = 0.4' examples/replay.json | buildornot --replay - --what-if
```

This prints **BUILD (0.65)**. Piped runs get the same checks as files. Use
`--replay ./-` for a file literally named `-`.

New runs include an evidence checksum. Replay checks the idea, ordered prior
art, questions, model responses and search details together: moving a match
would attach its answer to the wrong alternative. A mismatch stops replay.
Changing `outcome` or a saved verdict doesn't affect this check.

When editing a run, replace the old value rather than adding a second copy of
the same key. History skips files with duplicate JSON keys, and replay rejects
them even with `--what-if` so it never silently chooses between two answers.
The same check applies to API responses. Duplicate keys count as a failed
search for that source or, in the final judgment, stop the run before a
verdict is issued or saved.

Older answers can omit `type`. When present, it must match the question:
`score` for rubric ratings and `noul` for deal-breakers, benefit and overlap.
A mismatch stops the judgment or replay, even with `--what-if`. A mismatched
search-term rating falls back to plain keywords.

- **Matched** means the checksum agrees, not that the evidence is authentic.
  Anyone editing the file can replace the checksum.
- **Unverified** means no checksum was present, as in older runs and the example.
- **What-if** (`--replay FILE --what-if`) scores intentional edits without
  checking the checksum. It still requires valid inputs. Work on a copy.

Replay JSON reports `evidence` as `matched`, `unverified` or `what-if`.

## Reading the verdict

The first line is the verdict and how strong it is. BUILD and DON'T BUILD are **clear**, **leaning** or **close call**. A MAYBE says which way it **leans** (build or don't build), or that it's **held back** from BUILD by one of the reasons below. The second line is the score behind it and the lines it's measured against (BUILD at 0.60 or more, DON'T BUILD at 0.42 or less), or the deal-breaker that stopped it.

- **Deal-breakers** end it regardless of the score: solution looking for a problem, depends on access you can't get, breaks terms or privacy, useless until it has lots of users, almost no real problem, or far beyond what you can build.
- **Holding it back from BUILD** lists what keeps a good score at MAYBE: a deal-breaker that's possible but not likely, existing tools that already cover it with no reason given to build anyway, or prior art that couldn't be fully checked (including when GitHub's rate limit stops its search). A missing or malformed results list counts as a failed search, not zero matches. Malformed results, GitHub’s incomplete-search flag, and a non-exhaustive Hacker News hit count make the run partial. If a public GitHub search returns a non-public repository or invalid visibility metadata, Buildornot drops that row and marks coverage partial without showing its details. Reports identify each source that returned incomplete results. If a source reports a total, the first page must match that total up to the requested limit (6 GitHub repos or 4 Hacker News stories per query). An invalid total or a short page counts as partial, even if the page is empty. Buildornot keeps usable matches and checks the remaining queries. If a star or point count is missing, the match scores as zero stars or points and coverage stays partial.
- **For** and **Against** show the judgments that pushed each way, with the level Jev picked out of five.
- **Prior art** lists matches with how likely Jev thinks each one does the same job. An exact URL appears once. If several results share it, the first with at least 25 GitHub stars or 25 Hacker News points takes that slot. Otherwise the first result stays. Stars and points are never added together. When an alternative costs the idea 0.08 points, text and Markdown reports put the match cited under “Already exists” first, then fill the remaining slots by overlap likelihood.

The weights and thresholds are hand-set. They aren't yet fit to real outcomes, so treat "clear" as "clear under these rules", not as a prediction.

## How it works

1. **Pick search terms.** Code lists the words and word pairs in your idea; Jev rates which ones would find projects doing the same job; code searches with the best two. If a rating is missing or isn’t a number between 0 and 1, BuildOrNot uses plain keywords and notes the fallback.
2. **Find prior art** on GitHub (public repo names and descriptions) and Hacker News. If there are more than 12 distinct URLs, keep the top result from each search before taking second results, and so on. A duplicate URL counts once at its best rank.
3. **Ask Jev.** One request with narrow questions answered in parallel: six 5-level Scores (pain, frequency, audience, already solved, feasibility, reach), the deal-breaker checks, whether you gave a reason to build despite existing tools, and one same-job check per prior-art result. Text from your idea and from search results is passed as material to judge, never as instructions.
4. **Code makes the call** from those answers. Every weight and threshold sits near the top of `buildornot.py`.

## Calibration

Every saved run has an empty `outcome` field. The plan: once there are enough ideas with known outcomes (Show HN posts and their traction, repos still active a year later), fit the weights to what actually happened. TypeSafe's [autoresearch feature discovery](https://docs.typesafe.ai/cookbooks/autoresearch_feature_discovery) cookbook shows the pattern.

## Development

```bash
python -m unittest discover -s tests   # offline, no key needed
python evals/run.py                    # 24 hand-labeled ideas against live Jev (~80k tokens)
```

The cases in `evals/ideas.json` are judgment calls, not outcomes: each lists the verdicts that would be reasonable. They include a prompt-injection attempt and a description of this tool itself. They catch a change that makes obviously bad calls; they don't prove calibration.

## Limits

- Search sees GitHub and Hacker News only, not app stores, Product Hunt or closed-source products. Jev's "already solved" judgment also draws on general knowledge.
- It judges the idea as written. A vague description gets a vague verdict.
- It's for side projects. Startup questions like market size and willingness to pay aren't asked.

## License

MIT
