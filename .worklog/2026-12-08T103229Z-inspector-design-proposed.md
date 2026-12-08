# Memory inspector: probe and proposed design

- **Their words:**

  /superpowers:brainstorming Let's proceed with the **Memory Inspector** as our first extension. Defer the Health Audit and Enforcement Dry Run for now.

  The goal is to give the user a clear, accessible overview of what the project remembers without manually inspecting individual memory files.

  ## Agreed direction

  - Make it an explicitly invoked, slash-only skill, preferably `/never-say-it-twice:rules`. Verify that this works as expected for plugin-provided skills.
  - Present active, needs-review and retired rules in a concise, well-organized format.
  - Include relevant metadata: who established each rule, when, why, scope, applicability, expiration and enforcement status.
  - Reuse existing retrieval, rendering and secret protection mechanisms wherever appropriate.
  - Inspection should be read-only. It should not unexpectedly modify memory records.
  - Explicit inspection is an intentional exception to our existing contextual delivery policy. Update the documentation accordingly.

  I am fine with the output being presented through Claude. We don't need additional hooks or special infrastructure to control its presentation.

  ## Keep it simple

  This is a hackathon extension, not a new architectural layer. Do not build abstractions in anticipation of the Health Audit or other future extensions.

  Avoid changes to the core execution paths, additional runtime overhead and interference with the existing skills.

  Keep the feature easy to use and demonstrate in the submission video.

  Proceed with our established Superpowers workflow, update the relevant documentation, and open a separate PR for me to merge.

  We will reassess the other extension candidates after this one is complete.

- **What I did:**
  - I read the record parser, the rule rendering, the sweep and the retired-notice code, and my saved notes on hooks and skill load commands.
  - I built a throwaway plugin in the scratch folder (outside the repo) and ran three headless probes on CLI 2.1.339 with Haiku: a skill marked `disable-model-invocation: true` runs from `/<plugin>:<skill>` with Bash not pre-allowed; Claude does not have it in its skill list and a plain-words request did not start it; a Skill tool call for it is refused by Claude Code; its load-time command fires no PreToolUse hook.
  - I replied with what the probe showed and a short design for approval, with a sketch of the output. My own calls in it: a record that holds what looks like a secret is named and not shown, no arguments, the ended rules capped at the newest ten.
  - I saved their decisions and the probe facts in my memory notes (outside the repo).
  - I built nothing in the plugin.

- **Files changed:** none

- **Where it stands:** waiting for them: the design needs their approval before I write it up and plan the build.
