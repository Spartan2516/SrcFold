# Contributing

Bug reports, ideas and pull requests are welcome. For a larger change, please open an issue first.

## Set-up

You need Python 3.11 or newer and pip 25.1 or newer.

```console
git clone https://github.com/Spartan2516/SrcFold.git
cd SrcFold
python -m venv .venv
```

Activate the environment with `source .venv/bin/activate` on macOS and Linux, or with
`.venv\Scripts\Activate.ps1` in PowerShell on Windows. Then install the project and its tools:

```console
python -m pip install --upgrade pip
python -m pip install -e . --group dev
```

## Checks

CI runs the same commands:

```console
ruff check .
ruff format --check .
mypy
pytest --cov
python -m build
```

## Guidelines

- Add a test that fails without your change. For a bug, say in the test what went wrong.
- Keep results deterministic: sort before iterating over sets, and do not use the clock.
- Never execute, import or evaluate anything from a scanned repository.
- Never use the network at run time.
- New dependencies need a strong reason and a compatible license.
- If you change the ranking, run `python benchmarks/run.py` and
  `python benchmarks/heldout.py run DIRECTORY`, and commit the new reports, including results that
  became worse. Do not tune weights to the benchmarks, and do not change their expected files to
  improve a result. See [benchmarks/README.md](benchmarks/README.md).
- If the output changes, refresh the pictures with `docs/make_demo.py`, which explains what it
  needs, and the files in `examples/output` as described in [examples/README.md](examples/README.md).
- Add user-visible changes to `CHANGELOG.md`.
