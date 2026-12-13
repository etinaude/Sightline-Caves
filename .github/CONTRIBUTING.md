# Contributing

Thanks for helping. Bug reports, ideas and pull requests are all welcome; for anything big, open
an issue first so we can agree on the approach.

## Set up

Follow the [README's Install](../README.md#-install): `install.sh` sets up everything (ROS 2,
the Livox stack, Bun and the editor's Python venv in `~/livox/venv`). If you only work on the
editor or the website, you need just Python 3.12 and [Bun](https://bun.sh); see the README's
[Development](../README.md#-development) section for the day-to-day commands.

## Test

```bash
scripts/test_map_merge.sh -m "not slow"   # the editor's Python tests, as CI runs them (~1 min)
scripts/test_map_merge.sh                 # all of them, with the slow merges and wall meshes (~6 min)

cd visualiser/web
bun run check && bun test src && bun run build   # type-check, unit tests, website build
bun run format                                   # Prettier
```

The Firebase rules tests (`scripts/map_merge_firebase.sh test`, needs Java 21) and the rig's ROS
tests (`scripts/build.sh && scripts/test.sh`) aren't run by CI: run them if you change those parts.

## Commits and pull requests

- One change per commit, with a short imperative subject (`Skip the slow merge tests in CI`, not
  `skipped tests`), under ~70 characters.
- In the body, explain **why**: the problem, and why this is the fix. The diff already says what.
- Update the README in the same change if a command, setting or behaviour it describes changes.
- Never commit keys or a filled-in `.env`: the Firebase config lives in `visualiser/web/.env`,
  which git ignores.

By contributing you agree that your work is licensed under the project's [GPL-3.0](../LICENSE),
and to follow the [Code of Conduct](CODE_OF_CONDUCT.md).
