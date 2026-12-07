# Submission docs on main and pushed

- **Their words:**

  I meant commit on main and push - this branch was already merged

- **What I did:**
  - I looked at the state first. The remote already had the branch `submission-docs` at my commit `a9616b4`; I did not push it, and I do not know who did. The remote `main` was still at `b65778e` and did not hold that commit. GitHub lists no pull request for `submission-docs`.
  - I moved the local `main` forward to `a9616b4` (a fast-forward, no merge commit) and pushed `main`. The remote `main` is now at `a9616b4`.
  - I ran `./check` on `main`: no FAIL, one WARN, for the one work log entry not yet committed.
  - After writing this entry I commit it together with the entry before it on `main` and push, so the work log on the remote is complete. The reply says whether that went through.
  - I did not delete the branch `submission-docs`, locally or on the remote.

- **Files changed:** none besides this entry.

- **Where it stands:** done: the docs are on `main` on the remote. Still open, for them: the three statements about their own part in the build, and the two stale lines in `docs/how-the-plugin-works.md`.
