# Contributing to OpenPurchaseKit

We welcome both software developers and procurement professionals. You can
contribute a focused bug fix, test, example, documentation improvement, or a
proposal for a new procurement tool. Use fictional data only.

## How to contribute

1. Open or identify an issue describing the problem and expected behavior.
2. Discuss scope with a maintainer before investing in substantial new features.
3. Fork the repository, create a focused branch, and set up Python 3.12+ locally
   using the README instructions.
4. Keep domain logic independent from UI and I/O. Use type hints, explicit
   units, clear errors, and exact decimal arithmetic. Avoid rewriting unrelated
   code or adding dependencies without a demonstrated need.
5. Add relevant automated tests using synthetic fixtures. Run `ruff check .`,
   `ruff format --check .`, and `pytest` in the project environment.
6. Submit a pull request describing the change, rationale, verification and
   any known limitations. Maintainers review correctness, security, data
   integrity and simplicity before acceptance.

Contributions are offered under the project's MIT license. You must have the
right to share any submitted work. Do not include secrets, personal information,
company records or code owned by your employer or client.

## Using AI tools

You are welcome to use AI assistants or coding agents. You remain responsible
for what you submit, so please:

- Read the full diff yourself and be able to explain it.
- Run the checks listed above and report the actual results.
- Say in the pull request that AI was used and what it helped with.
- Never paste real procurement records or confidential data into an AI tool for
  this project.

Small, focused changes are easier to review. Pull requests that the author has
not read or cannot explain may be closed.

## Getting started without writing code

Propose a business rule, provide a fictional input and expected output, review
the documentation, or explain a common procurement workflow. See
[docs/roadmap.md](docs/roadmap.md) for future areas. No feature is approved just
because it is mentioned there; discuss the scope before implementation.
