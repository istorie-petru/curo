# Contributing to Curo

Curo is a single-user, self-hosted secretary: a small shell with plugins. Its scope is deliberately narrow, so open an issue
describing what you want to change and why before writing anything nontrivial.

## Before you start

Read these, in this order:

- [`README.md`](README.md): what Curo is and where things are.
- [`docs/laws.md`](docs/laws.md): what every change keeps (L numbers) and the bugs that kept coming back (R numbers).
- [`docs/decisions.md`](docs/decisions.md): what Curo is and why it changed from Curodav (D numbers).
- [`docs/canon.md`](docs/canon.md): what each feature is, how it behaves and how it looks.
- [`docs/rules/`](docs/rules/): how to build it: API, components, windows and inputs, back and front end, tests, writing.
- [`CLAUDE.md`](CLAUDE.md): the plugin contract and how code is brought over from Curodav.

What is still to do is on the roadmap boards [Curo web](https://github.com/users/istorie-petru/projects/5), [Curo Android](https://github.com/users/istorie-petru/projects/6) and [Curo desktop](https://github.com/users/istorie-petru/projects/7), one issue per item, titled by its ID.

## Running it

See [`docs/INSTALL.md`](docs/INSTALL.md). For a throwaway copy to look at a change, `cd webapp && ./run.sh preview` (the first
free port from 8310).

## Tests

```bash
cd webapp && ./check.sh
```

`./check.sh` runs the core tests and the tests tied to the changed files, then the speed check when server code changed.
`./check.sh --full` runs the whole suite and `./check.sh --help` lists the rest. A change that breaks a test updates the test in the
same change; a test that fails at random is a bug to fix, never retried or skipped (laws L7).

## Making a change

1. Work on `dev`, or a branch of it.
2. A feature belongs to one plugin, and a plugin never imports another except the `interface` of one it needs (laws L1).
3. A new or changed `/api/v1` call has its model, and `api/openapi.json` and the clients are written again (laws L3).
4. Add or update the tests for what you change, and run `./check.sh`.
5. Commit messages say what changed and why, not "wip" or "fix", and carry no AI co-authorship trailers.

## Releases

Work happens on `dev`. Curo counts its own versions from 6: until the first stable release, Curo 6, `dev` carries `6.0.0-dev`.
A release lands on `main` as one commit titled `vX.Y.Z: <title>` (a short name for the release, not a list of changes) and updates,
in that same commit:

- [`VERSION`](VERSION), the source of truth
- `version` in [`pyproject.toml`](pyproject.toml) and [`webapp/pyproject.toml`](webapp/pyproject.toml)
- `VERSION` and `TITLE` in [`webapp/src/release.py`](webapp/src/release.py), which the Settings banner shows
- [`CHANGELOG.md`](CHANGELOG.md), a new `## [X.Y.Z]` entry above the previous one
- `uv.lock`, by running `uv lock` from the repository root after the version bump

The minor version (`6.Y.0`) grows with a normal batch of features and fixes; the major number names the Curo (Curo 6, Curo 7) and
changes only for something that breaks compatibility. `main` is never force-pushed and pushed commits are never rewritten.

## Reporting bugs

Open an issue with the steps, what you expected and what happened. For a security issue see [`SECURITY.md`](SECURITY.md) instead.

## License

By contributing, you agree that your contributions are licensed under the project's [AGPL-3.0 license](LICENSE).
