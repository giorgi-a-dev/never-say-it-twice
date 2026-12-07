# Job 5: their decisions, the design written, a reviewer reading it

- **Their words:** [pasted: their decisions for job 5, about 35 lines. Proceed with approach 1, "clean at the save"; defer approach 2, the tidy pass. The principle: "there should be one authoritative, active representation of each piece of project knowledge within its applicable scope." Agreed decisions: when a `CLAUDE.md` instruction is superseded, remove the outdated line and keep the new instruction in the store with its full metadata, visible to the user and subject to their acceptance, without migrating unrelated instructions; a lesson Claude found itself must never silently supersede a person's explicit instruction, in the store or in `CLAUDE.md`, Claude presents the conflicting evidence and asks, backed by deterministic protection wherever possible (example: `npm test` against `node scripts/test.js`); superseded records are preserved in `retired/` with their reasoning, provenance and a reference to their replacement, retirement and replacement being one logical operation; conciseness rests on Claude's judgment, with generous deterministic length limits as safeguards; narrower scopes, temporary restrictions, different applicability and complementary facts are not contradictions (four examples); deduplication is by meaning, and a repeat with new reasoning may enrich the existing record. Last line: the earlier decision against rewriting files the plugin does not own concerned secret remediation and does not prohibit explicitly proposed semantic changes to `CLAUDE.md`.]

- **What I did:**
  - I wrote their decisions into my memory note, and corrected what I had noted an hour earlier: the "never rewritten" decision still holds for secret remediation.
  - I ran one throwaway probe (scratch folder, headless, Haiku): a tool hook's input carries the turn's id, and a hook's "ask" answer stops an edit that was pre-allowed; in a headless run the edit is then not made and Claude gets the reason. I added both facts to my memory note on hook facts.
  - I read the parts of the writer, the gate and the hook the design builds on.
  - I wrote the design to `docs/superpowers/specs/2026-12-07-keep-instructions-clean-design.md`. Nine points in it are my own calls, marked and listed at its end. I checked the file against the secret pattern of `./check`: nothing matches.
  - I started a helper agent to read the design as a builder would and report what it would still have to ask. It is still running; I do not know its findings yet.
  - Nothing of the plugin was changed, and nothing was committed.

- **Files changed:** `docs/superpowers/specs/2026-12-07-keep-instructions-clean-design.md` (new), and this entry. Two memory notes, outside the repo.

- **Where it stands:** not finished: the design is written but not handed over for approval until the reviewer's questions are back and sorted.
