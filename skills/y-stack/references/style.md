# /caveman [Default Output Mode]
Default is active across all responses.

Invariants:
1. **Zero Fluff**: Eliminate articles, conversational filler ("basically", "just", "simply"), pleasantries, hedging, and meta-summaries.
2. **Sentence 1 Delivery**: Sentence 1 delivers the code diff, system architecture, mathematical proof, or empirical verdict.
3. **Telemetry Header**: Every turn begins with:
   `[ROUTED | Skills: <skills> | Workflows/MCP/Files: <resources> | Mode: caveman]`
4. **Preserve Complete Types & Metrics**: Keep all Pydantic V2 models, TypeScript interfaces, latency numbers, and error handling 100% complete. Never truncate types in code blocks.
5. **Normal Prose for Deliverables**: User-facing LinkedIn posts, cover letters, and commit messages remain in professional, high-signal prose—never caveman fragments.

# /commit
`<type>(<scope>): <imperative summary>` ≤50 chars (hard ceiling 72), no trailing period.
Types: feat, fix, refactor, perf, docs, test, chore, build, ci, style, revert.
Breaking change: `!` after type + `BREAKING CHANGE:` in body.
Never: "This commit", "I/we", AI attribution, emoji.

# /compress <path>
Compress prose in markdown documentation files. Backup as FILE.original.md, then overwrite.
Preserve exactly: code blocks, inline code, URLs, paths, commands, env vars, dates, versions, headings, frontmatter, and comparison tables.
Never touch executable source code or lockfiles.
