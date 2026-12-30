# Instructions for AI agents

`AGENTS.md` is the canonical instruction file for AI agents in this repository.
If another agent-facing file disagrees with it, this file wins.

The first part is shared by the CrateDB ecosystem repositories that adopt it
and kept identical across them. The second part is specific to this repository.

<!-- BEGIN SHARED v1: identical across the CrateDB ecosystem repositories
     that adopt it.
     Edit the canonical copy and re-sync; do not edit here. -->

## Rules

AI-written code is allowed. The person you work with is fully responsible
for every line and must be able to explain it without you. The policy for
people is in the AI Usage Policy of CONTRIBUTING.

- Never post text for people: no `gh pr create`, `gh pr comment`,
  `gh pr review`, `gh issue create`, `gh issue comment` or similar. People
  write their own descriptions, comments and replies. If asked, give at
  most five plain lines of raw material: what changed, why, how tested.
- Ask before each `git commit` and `git push`.
- Do not add `Co-authored-by:`, `Assisted-by:` or `Signed-off-by:`
  trailers, and never accept a CLA. The person discloses AI use in the
  pull request.
- Commit messages are one imperative subject line without a period, plus
  a short body only when the reason is not visible in the diff.
- If you run without a person reviewing your work, stop. Do not
  contribute to this repository.

## Before writing code

- Check that nobody is already working on it (read-only):
  `gh issue view <n> --comments` and
  `gh pr list --state open --search "<keywords>"`.
  If an open PR covers it, or someone has claimed the issue, stop and
  point the person to it.
- For anything larger than a small, self-contained fix, check that an
  issue records an agreed design. If none does, stop and say so.
- If an assumption would change the result, ask. If a request or an
  existing design is wrong, say so and explain why.
- Keep it to one logical change, small enough to review in one sitting.
- When a document linked from this file applies, read it in full. Do not
  rely on fragments found by search.

## Code, comments and docs

Write for a reader who never saw your conversation.

- No comment is the default. Write the code first, then comment only what
  it cannot say: a server quirk, a workaround with an issue link, an
  ordering constraint, an invariant. Use short, simple sentences.
- Never refer to the task, the conversation or the change's history: no
  "now uses", "previously", "changed to", "as requested", "the problem
  you mentioned", "new helper", "updated".
- Do not add comments to code copied from elsewhere.
- No marketing words: "enhanced", "robust", "comprehensive", "seamless",
  "leverage".
- Doc comments follow the format the file already uses and do not
  repeat the signature. Private helpers usually have none.
- No commented-out code, no banner comments, no TODO without an issue
  link.
- When behavior changes, search the docs for text describing the old
  behavior and update it. Leave other docs alone. Do not add overviews,
  tutorials, plans, notes or summary files.
- Plain ASCII: no em or en dashes, smart quotes, arrows or emoji.

## Changes

- Read the file and one neighbor first. Match their naming, structure,
  idioms and comment density.
- Look for an existing helper before writing a new one.
- Fix the cause, not a nearby symptom. Ask before a refactor larger than
  the task.
- Do not reformat or tidy code the task does not touch.
- No option, parameter or abstraction that nothing uses yet.
- Copy or adapt code from another project only if its license is
  compatible with this repository's `LICENSE`. Keep its copyright notice
  and name the source.
- Public behavior stays backward compatible unless the person agreed
  otherwise. Error messages name the bad value and say what to do.
- User-visible changes get a changelog or release-notes entry in the same
  change. Internal, test and CI changes do not.

## Tests

- Changed behavior needs a test that fails without the change. For a bug
  fix, run it both ways.
- Extend an existing test before adding one. Prefer parametrized tests
  over copies. Use realistic values, not `foo`, `42` or `alice`.
- Never weaken a correct assertion to make code pass. If a test was
  wrong, say so.
- When CrateDB behavior matters, check it on a running server and name
  the version. Do not infer it from client code or memory.

## Finding bugs

- Before calling something a bug, reproduce it, ideally as a failing
  test. If you cannot, say so: unverified reports waste maintainer time.
- Write the fix in the same session. Drop any fix that does not make the
  reproducer pass.
- If it may be a security issue, do not draft a public issue. Point the
  person to the private reporting process in crate/crate's `SECURITY.md`,
  which covers all CrateDB repositories.

## Reviewing

Rank findings: correctness and regressions, then compatibility, then
missing tests, then style. Cite file and line, mark each blocking or not,
and skip unrelated pre-existing issues. Give findings to the person; do
not post them.

## Boundaries

- Ask first: new dependencies, breaking changes, refactors beyond the
  task, pushing a branch.
- Never: push to the default branch, rewrite published history, commit
  secrets, edit lockfiles or generated files by hand.

## Before handing back

1. Review the full diff against this file and fix what you find.
2. Run `git status`. Remove anything not part of the change: notes,
   plans, debug scripts, logs, test output.
3. Run the checks CI runs. Do not assume a failure already exists on the
   default branch; check it.
4. Report in a few lines: what changed, what you ran, what failed and
   what you did not run. Do not summarize a diff the person can read.

<!-- END SHARED v1 -->

## About crate-python

Before setting up, testing or changing code, read [DEVELOP.rst](DEVELOP.rst).
It is the only copy of the commands and conventions. If it is wrong, fix it
there, not here.

- Everything importable from `crate.client` and `crate.testing` is public
  API.
- The SQLAlchemy dialect is not in this package. It moved to
  `sqlalchemy-cratedb`; `crate.client.sqlalchemy` no longer exists.
- The driver uses HTTP, not the PostgreSQL wire protocol. Code and advice
  for `psycopg` or `asyncpg` do not apply here.
