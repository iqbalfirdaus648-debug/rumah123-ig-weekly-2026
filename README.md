# Rumah123 Weekly IG Post Generator

Every Monday this pipeline reads the past week's Indonesian property news, has an LLM choose the 3 stories that matter most to Rumah123's audience, writes an on-brand Instagram post for each (caption, hashtags, feed card, image brief, alt text), **checks every number in the post against the source article in code**, sends failed posts back for a repair round, and puts the results in a review queue for a human to approve.

It comes in two equivalent forms that share the same prompts:

| | Python (`src/ig_generator`) | n8n (`n8n/rumah123_weekly_ig_generator.json`) |
|---|---|---|
| Runs | GitHub Actions cron, or locally | n8n Schedule Trigger |
| Output | `outputs/<week>/` Markdown preview, JSON, 1080×1350 PNG cards | Rows in a Google Sheet content calendar |
| Dependencies | Python standard library (+ Pillow for cards) | Core n8n nodes only |

![Sample week](samples/2026-W49-replay/grid.png)

**→ [See the sample week with full captions](samples/2026-W49-replay/README.md)**

---

## How it works

```mermaid
flowchart LR
    A[Schedule<br/>Mon 08:00 WIB] --> B[3 RSS feeds<br/>Google News x2 + ANTARA]
    B --> C[Filter in code<br/>keywords, blocklist,<br/>7-day window, dedupe,<br/>skip stories used before]
    C --> D[LLM: SELECT<br/>score + pick 3 stories<br/>extract key facts<br/>temp 0.2]
    D --> E{Key facts grounded?<br/>numbers exist in source}
    E -->|drop ungrounded facts| F[LLM: WRITE<br/>caption + image fields<br/>temp 0.8]
    F --> G{VALIDATOR in code}
    G -->|pass| I[Render / Sheet row<br/>status: Ready for review]
    G -->|fail| H[LLM: FIX<br/>exact problem list<br/>temp 0.3]
    H --> G
    G -->|still failing after 2 fixes| J[status: Needs human review]
```

### The three prompts (all in [`prompts/`](prompts/))

1. **[`select_news.md`](prompts/select_news.md)**: the LLM acts as the content editor. It scores each candidate on *impact on a buyer's decision*, *freshness*, *fact richness* and *brand safety*, rejects anything that would read like an ad for a single bank or developer (or is a disaster/crime story), picks 3 **different** topics, and extracts 3-5 key facts copied from the text. It also labels each story `final | planned | proposal | event`.
2. **[`write_post.md`](prompts/write_post.md)**: built from my Section 1 prompt (brand voice, "kamu" Bahasa Indonesia, banned buzzwords, hook ≤ 12 words, forced-choice A/B comment trigger, soft "Kalau berguna" CTA) plus **fact rules**: only facts from the story, every number must appear exactly as written, not-final news must be labelled as such, never promise approval/prices.
3. **[`fix_post.md`](prompts/fix_post.md)**: gets the validator's exact problem list and the story, and changes only what is broken.

### Why a validator in code

Telling a model "don't invent numbers" lowers the error rate but does not remove it, and in property finance one wrong figure (an interest rate, a salary cap) makes the post misleading. So [`validate.py`](src/ig_generator/validate.py) enforces the rules deterministically:

- every number in caption / headline / subheadline must exist in the source (treats `1,31` = `1.31`, `217.291` = `217291`, `Rp30` = `Rp 30`)
- stories marked planned/proposal must say so ("digodok", "rencananya", "belum final", ...)
- hook ≤ 12 words, body ≤ 160 words, CTA ≤ 25 words, 5-6 hashtags incl. `#Rumah123`
- required parts present: `Catatan:`, `A.`/`B.` lines, `Jawab A atau B`, `Kalau berguna`, `Sumber: <outlet>, <dd/mm/yyyy>` with the correct date and outlet
- banned phrases (`dijamin`, `100%`, `solusi`, `Komen di bawah ya!`, fear/urgency phrases)

Problems are phrased so they can be pasted straight into the fix prompt.

---

## Run it

```bash
git clone <this repo> && cd rumah123-weekly-ig-generator
pip install -r requirements.txt          # only Pillow, for the PNG cards

# 1) No key, no network: whole pipeline on a saved news snapshot with a template "LLM"
PYTHONPATH=src python -m ig_generator --provider mock --feed-file tests/fixtures/news_2026-W49.xml --no-fulltext --days 30

# 2) Live: real news this week + Gemini (free key from https://aistudio.google.com)
export GEMINI_API_KEY=...
PYTHONPATH=src python -m ig_generator --provider gemini --posts 3
#    also: --provider openai | anthropic   (set OPENAI_API_KEY / ANTHROPIC_API_KEY; LLM_MODEL to override)

# 3) Tests (validator, filters, n8n parity, end-to-end mock run)
python -m unittest discover -s tests -v
```

**Automated weekly run:** add `GEMINI_API_KEY` under *Settings → Secrets and variables → Actions*. [`.github/workflows/weekly.yml`](.github/workflows/weekly.yml) runs every Monday 08:07 WIB (or on demand via *Run workflow*) and commits `outputs/<week>/` back to the repo. Stories already used are remembered in `data/seen_stories.json`, so the same news is not posted twice in a row.

**n8n:** *Import from file* → `n8n/rumah123_weekly_ig_generator.json`. Create a *Header Auth* credential (`x-goog-api-key` = your Gemini key) for the three Gemini nodes and a Google Sheets credential, and set the Sheet ID. The JSON is **generated** by [`scripts/build_n8n.py`](scripts/build_n8n.py), which injects `prompts/*.md` and the JS port of the validator (`n8n/code/*.js`) into the Code nodes, so the two versions cannot drift. CI fails if the export is stale.

---

## What went wrong while building it (and what changed)

- **The validator rejected every correct post at first**: it read the "123" in *Rumah123* as a made-up number. Fixed by ignoring digits glued to letters, which then broke the one place where that rule is wrong: `Rp30,02` (Rupiah written without a space) must still be checked, so `Rp` is split off first. Both cases are unit tests now.
- **"akan" matched inside other words.** The "is this proposal labelled as not final?" check used a substring test, so a caption with no hedge at all passed because the letters "akan" appeared inside a longer word. Switched to a whole-word regex; the test that caught it is `test_proposal_must_be_labelled`.
- **Card headlines overflowed the image** with character-count wrapping (bold glyphs are wider than average). Now wrapped by pixel width, the headline shrinks until it fits in 3 lines, and "Rp 20" is never split across lines.
- **The mock run showed a blank model name** in the output header, which would make a real run's report ambiguous about which model wrote it. Every provider now reports its model, and the replay provider reports where its responses came from.

## Known limitations (handled, not solved)

- **Google News links are JavaScript redirect wrappers**, so the article body can't be fetched from them; those posts are written from headline + snippet only. Mitigations: a direct publisher feed (ANTARA) whose links resolve to full text (capped at 2,500 chars), and the selector scores *fact richness* so thin items lose.
- **A selector hallucination would become a writer hallucination**, because the writer trusts `key_facts`. Key facts are validated against the source *before* writing and ungrounded ones are dropped.
- **Only numbers are machine-checked.** A wrong name or eligibility rule without a digit would pass the validator; that is what the human review step is for (and see "next" below).
- **Two implementations can drift.** The n8n JSON is generated from the same prompt files by `scripts/build_n8n.py`, CI fails if the export is stale, and `tests/test_n8n_parity.py` runs the n8n Code nodes in Node.js (n8n globals mocked) and asserts the JS validator returns exactly the same problems as Python on 7 cases. The workflow has been unit-tested this way, not yet run end-to-end inside a live n8n instance.

## Design decisions

- **Human in the loop, on purpose.** Output is a review queue (`Ready for review` / `Needs human review`), not auto-publishing. News about rates and government schemes changes, and a brand account posting a wrong figure costs more than the 2 minutes of review.
- **Different temperatures per step.** Selection 0.2 (consistent judgement), writing 0.8 (varied hooks), fixing 0.3 (change only what's broken).
- **Brand safety is in code, not only in the prompt.** Disaster/crime keywords are blocked before the LLM sees them; single-bank promos are rejected by the selector (the sample run rejected a "KPR from 1.31%" expo promo for exactly this reason).
- **Provider-agnostic, zero dependencies.** Plain `urllib`, so it runs on a fresh GitHub runner with no SDKs; Gemini by default because its free tier needs no credit card.

## What I would do next

- Fetch full article text through a reader service so Google News items are as fact-rich as direct feeds.
- Carousel mode: turn the "what it means for you" bullets into slides 2-4.
- Feed engagement back in: log likes/comments per hook style and A/B debate topic, and give the selector last month's winners as examples.
- Generate the image from `image_brief` with an image model, and add a second-model "fact checker" pass for claims that aren't numbers (names, eligibility rules).

## Repo map

```
prompts/                 select_news.md, write_post.md, fix_post.md  ← the prompts (single source of truth)
src/ig_generator/        fetch.py, llm.py, validate.py, pipeline.py, render.py, mock.py, __main__.py
n8n/                     rumah123_weekly_ig_generator.json (import this), code/*.js (Code node sources)
scripts/build_n8n.py     builds the n8n JSON from prompts/ + n8n/code/
tests/                   unit tests, n8n parity harness, saved news snapshot (week 49, 2026)
samples/2026-W49-replay/ sample output (see note inside)
outputs/<week>/          live weekly runs land here
.github/workflows/       weekly.yml (cron), tests.yml (CI)
```
