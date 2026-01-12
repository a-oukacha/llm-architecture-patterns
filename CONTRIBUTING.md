# Contributing

Thanks for reading closely enough to want to fix something. This is a written catalog of
architecture patterns, so most contributions are about **accuracy, sharper trade-offs, and war
stories**, not code.

## What is most welcome

- **Corrections.** A pattern that is wrong, an API that has moved, a claim that no longer holds. The
  LLM and agent ecosystem moves monthly; some of this will drift. Call it out.
- **Sharper trade-offs.** If a chapter presents one side of a debate too kindly, or misses a force,
  say so. The value of this catalog is the honest "when do you NOT use it" - help keep it honest.
- **War stories.** A concrete failure you saw in production makes an anti-pattern land. Anonymized is
  fine.

## House rules

- **Patterns over frameworks.** Write about the *pattern* and the *force* it resolves. Where you show
  code, keep it framework-agnostic and mark which generation of APIs it targets. Don't turn a chapter
  into a tutorial for one library.
- **Every pattern answers "when NOT to use it."** If a change adds or expands a pattern, it has to
  keep that question answered.
- **Keep the chapter template.** Each chapter follows the same 8-part structure (pattern/force,
  system design, architectural discussion, real-world use case, tiered tips, senior reflexes,
  anti-patterns, enterprise-pattern mapping). Stay inside it.
- **Plain ASCII prose.** No emoji, no em-dashes, no smart quotes in the prose. ASCII-art diagrams
  inside fenced code blocks are welcome - keep them aligned in a monospace font.

## Before you open a PR

The CI runs two cheap checks; you can run them locally:

```bash
make links        # every relative markdown link resolves
make shellcheck   # serve.sh is clean (needs shellcheck installed)
```

If `make links` passes and your prose stays ASCII, you are good. Open the PR with a one-line summary
of what changed and why. Small, focused PRs get merged fastest.

## Reading it locally

```bash
make serve        # docsify on localhost:3005
```

Or just open the Markdown files in `patterns/` - they read fine on their own.
