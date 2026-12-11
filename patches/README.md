# Versioned corrective overlays

Original source: Nikolay-Shirokov/cc-1c-skills, copyright Nick Shirokov, MIT,
Python-port commit `052f5bb18f7120f033f2f302fd4ddb5945db3edb`.
The original license is retained by the installer. These MIT corrective edits
cover the nine independent failed scenarios, grouped into eight affected scripts.

`manifest.json` fixes each original input SHA-256, output SHA-256 and patch-file
SHA-256. `scripts/patches.py` requires exactly one occurrence of each context,
verifies both input and output, and checks Python syntax. Unexpected upstream or
patch bytes abort installation rather than applying a fuzzy edit. The source
cache and dependency-lock Git hashes continue to describe untouched upstream.

The installer applies overlays to in-memory source bytes before writing the
managed destination. Updating an existing installation and a fresh install use
the same overlays. `TOOLKIT-PROVENANCE.json`, this manifest and the install
ownership hashes document the derivative. Overlays are not applied to upstream
repositories or independent test-result files. Status remains beta pending the
independent tester's acceptance; focused engineering checks are not that acceptance.
