# Change documents

One file per pull request, numbered in order of the pull requests (not of the roadmap steps): `NNN-short-name.md`. Each file records:

1. **Asked** — what was requested (with the decisions taken and who took them).
2. **Done** — what changed, by area (backend, frontend, docs), and what was deliberately left out.
3. **How to test** — manual steps, with any test accounts or commands.
4. **Unit tests** — what is covered and the test run result.
5. **Mass and load tests** — dataset, Locust scenario, results against the targets in
   [requirements §8.1](../requirements.md#81-scalability-targets-large-library) (from step 3 on).
6. **Neutral review** — the verdict of a fresh reviewer that read only the documentation, and what was changed
   because of it.

| # | Pull request | Topic |
|---|---|---|
| 001 | [#1](https://github.com/felipebvasco/biblioteca-standalone/pull/1) | [Scope of the self-hosted edition](001-standalone-scope.md) |
| 002 | [#2](https://github.com/felipebvasco/biblioteca-standalone/pull/2) | [Single library](002-single-library.md) |
| 003 | [#3](https://github.com/felipebvasco/biblioteca-standalone/pull/3) | [Scalability](003-scalability.md) |
| 004 | [#4](https://github.com/felipebvasco/biblioteca-standalone/pull/4) | [Demo library for manual testing](004-demo-data.md) (outside the roadmap) |
| 005 | [#5](https://github.com/felipebvasco/biblioteca-standalone/pull/5) | [The library in the header and the browser tab](005-library-tab-and-header.md) (outside the roadmap) |
| 006 | [#6](https://github.com/felipebvasco/biblioteca-standalone/pull/6) | [Fixes from the first end-to-end browser test](006-test-log-round-1.md) (outside the roadmap) |
| 007 | [#7](https://github.com/felipebvasco/biblioteca-standalone/pull/7) | [Server sizing by library size](007-server-sizing.md) (outside the roadmap) |
| 008 | [#8](https://github.com/felipebvasco/biblioteca-standalone/pull/8) | [Fixes from the second end-to-end browser test](008-test-log-round-2.md) (outside the roadmap) |
| 009 | [#9](https://github.com/felipebvasco/biblioteca-standalone/pull/9) | [Fixes from the third end-to-end browser test](009-test-log-round-3.md) (outside the roadmap) |
