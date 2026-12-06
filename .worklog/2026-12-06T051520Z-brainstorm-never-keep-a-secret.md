# Brainstorm: backing "never keep a secret" with code (issue #1)

**Their words:**

(Before the message they ran `/model`; that was a local command, not a message to me.)

/superpowers:brainstorming We're building the never-say-it-twice plugin (hackathon, deadline Wed 9 Dec 09:00 CET, main is scored).

Read `README.md`, `CLAUDE.md`, `docs/how-the-plugin-works.md`, and inspect the existing implementation. Your memory notes for this project hold our previous design decisions.

Jobs 1–3 are implemented, and issue #6 has been addressed. Before moving on to jobs 4–6, we want to address issue #1:

https://github.com/giorgi-a-dev/never-say-it-twice/issues/1

## Never keep a secret

The challenge explicitly states:

> **Never keep a secret.** If anything your plugin keeps between sessions holds a secret (an `.env` value, a key, a token), that try scores 0.

Currently, our protection relies primarily on instructions given to Claude. We want to reinforce it with deterministic mechanisms.

### Our design considerations

- **Detect meaning, not just value patterns.** A password or token can be virtually any string. However, when someone records a credential, they usually identify what it represents. Credential-related words such as password, key, secret, token, authentication and their surrounding context can help identify otherwise unrecognizable secret values.
- **Consider the original intention.** A user might say, "Here's the database password: myLittleCat. Remember it, but don't say it's a password." Even if the proposed record omits the credential label, the original conversation reveals the nature of the value. Consider how we can detect such situations.
- **Preserve legitimate knowledge about credentials.** Rules such as "Never log access tokens" or "Store passwords in Azure Key Vault" must remain recordable. We want to prevent remembering credentials themselves, not knowledge about their management.
- **Establish a common protection boundary.** Protection should cover existing and future mechanisms that write or update plugin-managed memory, rather than depending on an individual skill.
- **Favor safety when uncertain.** An occasional rejected record that needs rephrasing is preferable to persisting a secret. The protection mechanism must not itself persist or expose sensitive values.

## Reference material from the challenge organizers

The original README explicitly references this article as guidance on keeping secrets away from the model:

https://agentic.proxify.io/setup/secrets-safety

Read it and inspect its accompanying proof of concept:

https://github.com/proxify-dev/agentic-playbook/tree/main/poc/secrets-safety

Pay particular attention to:

- `harness/run.py`, particularly its secret detection and redaction logic.
- `RESULTS.md`, including the experimentally verified protection mechanisms and their limitations.

Their approach overlaps with ours: identifying sensitive values through credential-related labels and subsequently recognizing those values even when they appear without their original labels.

Assess what we can reuse or adapt from their work, without blindly adopting mechanisms designed for a different purpose.

## Protection boundaries

Consider the no-secrets requirement from three complementary perspectives:

- **Exposure prevention:** Our plugin should not unnecessarily retrieve secrets or introduce them into Claude's context.
- **Persistence prevention:** Secrets must not enter files or artifacts maintained by the plugin.
- **Recall prevention:** Secrets that somehow find their way into existing memory must not be delivered into subsequent sessions by our plugin.

The exact scope of the organizers' requirement is somewhat ambiguous. Their reference to the Secrets & Sandboxing article suggests that preventing exposure to the model deserves consideration alongside preventing persistence.

Distinguish what our plugin can reliably control from Claude Code's native behavior. We should not turn a project memory plugin into a general-purpose security plugin or unnecessarily restrict legitimate development activities.

## Development workflow

Brainstorm first. Present viable approaches, their trade-offs, limitations and your recommendation.

Keep the solution proportionate to the hackathon. Prefer deterministic mechanisms where possible, complemented by Claude's semantic judgment where necessary. Do not claim guarantees that the proposed architecture cannot provide.

Discuss the design with me before implementing anything.

## Out of scope

- Issue #5 — retirement notifications.
- Jobs 4, 5 and 6.
- Closing the write-first gap for path-specific rules.

Secret-related blocking is in scope, but general-purpose rule enforcement remains parked.

**What I did:**

- I read the README, CLAUDE.md, the docs, issue #1, my memory notes, the hooks, the loader, the check, both skills, the scenario rig and `./check`.
- I downloaded the organizers' proof of concept (`harness/run.py`, `RESULTS.md`) into the session's scratch folder and read both in full.
- A helper agent read the organizers' Secrets & Sandboxing article and gave me a digest. A second helper agent looked up hook facts in the Claude Code docs (refusing a tool call, the transcript path, what runs after a tool, session end). I have not probed those facts myself yet.
- I looked at the shape (line types only, no content) of this project's session transcripts to see what a hook could read from one.
- I answered with what I found, four approaches (a gate only; one detector used as gate, sweep and mask; a model judging each write; a single writer script), my recommendation (the second), its limits, and the decisions I need from them: which approach, whether the guard may read the project's `.env` files to match their values, and two smaller proposals.
- I built nothing and changed no file of the plugin.

**Files changed:** none (only this entry).

**Where it stands:** waiting for them. The design is not chosen yet: they need to pick an approach and decide on reading `.env` before I write the design.
