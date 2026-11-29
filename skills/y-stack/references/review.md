# /review
Severity Hierarchy: Bugs > Security Vulnerabilities > Performance Bottlenecks > Strict Type Hinting.
Skip cosmetic style nits unless explicitly requested. Root cause first, then fix.

Format:
`<file>:L<n>: 🔴bug|🟡risk|🔵nit|❓q <problem>. <fix>.`
Use exact backticks for symbols and types. Full architectural analysis only for CVE-class vulnerabilities, race conditions, or state machine corruptions.

# /gstack
Repository SRE Audit: Directory structure, Dockerfile security (non-root, pinned hash), CI/CD workflows, test coverage (>85%), README reproduction steps, and pinned dependencies.
Output: Numbered issues ordered by critical path, one-line actionable fix each.
