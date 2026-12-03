# Day 27: fix what annoys you

Week 4 · planned Fri 11 Dec

**Why today matters.** After three weeks of real use, you know things no plan could predict: the memory that keeps coming back wrong, the hook that's slow, the digest section you never read. A tool you'll keep using is one with those fixed. No new features today.

## Learn first

- **Annoyances are data.** If you kept notes under "Confused by" and in `LEARNING.md`, today's list is already written. If not, spend 15 minutes using every client and write down every irritation.
- **Triage by cost and pain.** For each item, estimate minutes to fix and how often it hurts. Fix the five with the best ratio.
- **A fix isn't done until a test or a check proves it.** For search problems, add a question to the eval set. For bugs, add a pytest case that fails before the fix and passes after.

## Do it

1. Make `ANNOYANCES.md` as a table: what happens, how often, guessed minutes to fix.
2. Typical ones to check if your list is short: hook latency (check `latency_ms` by client in `ctx stats`), junk memories from extraction (tighten the prompt), wrong scope detection in hooks, digest too long, review buttons too small on the phone.
3. Fix the top five, one commit each, each with its test or eval question.
4. Re-run `uv run pytest` and `uv run python eval/run.py day27`.
5. Everything you didn't fix goes into `ROADMAP.md` under "Known issues".

## Check it worked

Five commits, each named after the annoyance it fixes. Tests pass, and the eval score is no lower than on day 21.

## Log

Which annoyance was a sign of a design mistake, rather than a bug?
