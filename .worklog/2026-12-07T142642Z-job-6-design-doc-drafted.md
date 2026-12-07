# Job 6: design doc drafted, reviewer reading it

**Their words:**

[pasted: their decisions on job 6 — approaches A and B together, C on explicit request, not D; the principle "the plugin enforces the user's decisions against Claude, not against the user"; agreed decisions on enforcement, escalation, user-driven escalation and authority; user-authorized exceptions; closing the write-first gap; lifecycle and consistency; refusal behavior; performance and scope; "Proceed with the established Superpowers development workflow"; about 75 lines]

**What I did:**

- I wrote the design doc `docs/superpowers/specs/2026-12-07-stop-rule-being-broken-design.md` from their decisions. The parts I had to work out myself are marked "(my call)" in it and listed at its end: the `forbids` form, the `block` / `unblock` / `except` writer verbs, the two-key exception (named by the person, asked for by Claude), the hold's time window.
- I started a helper agent to read the doc as a builder would and report open questions. It had not reported back when I wrote this.
- I ran one probe with a throwaway plugin in the scratch folder (one headless run, Haiku): a held Write made again runs; three Writes sent in one step have their hooks run one after another, 0.27 s apart; the prompt hook's input carries `prompt_id`. I changed the hold's window in the doc from 2 seconds to 1.5 seconds after the last hold, on that result.
- I saved their job 6 decisions and the probe results in my memory notes.

**Files changed:**

- `docs/superpowers/specs/2026-12-07-stop-rule-being-broken-design.md` (new, not committed)
- my memory notes outside the repo (`plugin-design-decisions.md`, `hook-facts-verified-by-probe.md`, `MEMORY.md`)

**Where it stands:** not finished. The reviewer's questions are still to come; after them I hand the doc over for approval. No plugin code is written.
