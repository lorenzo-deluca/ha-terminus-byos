# Contributing

Thanks for helping. Bugs and ideas go in [issues](https://github.com/lorenzo-deluca/ha-terminus-byos/issues);
code goes in a pull request against `master`. Direct pushes to `master` are blocked.

## Set up

You need Python 3.14, the version current Home Assistant runs on.

```bash
python3.14 -m venv .venv && source .venv/bin/activate
pip install -r requirements_test.txt pytest-cov ruff
```

## Before you open a pull request

```bash
ruff check . && ruff format --check .
pytest --cov=custom_components.terminus_byos
```

CI runs the same commands plus [hassfest](https://developers.home-assistant.io/blog/2020/04/16/hassfest/)
and the HACS validation. A pull request is merged when they are green.

- **Tests**: new behaviour comes with a test. The suite mocks the Terminus API, so it needs no server.
- **Terminus API**: check fields and endpoints against the
  [Terminus source](https://github.com/usetrmnl/byos_hanami): `config/routes.rb`, `app/serializers/`
  and `doc/api.adoc`. Fields that older servers do not send must stay optional.
- **Translations**: a new entity or service needs strings in `strings.json`, `translations/en.json`
  (the same text) and `translations/it.json`.
- **Docs**: user-visible changes go in `README.md` and under a new version in `CHANGELOG.md`.

## Releases

The maintainer publishes a GitHub release tagged `vX.Y.Z`. The release workflow writes the
version into `manifest.json` and attaches `terminus_byos.zip`, which HACS installs.
