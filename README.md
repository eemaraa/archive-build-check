# Archive Build Check

Check that the **exact ZIP you distribute** contains the files users need to
build your project. Run it offline with Python 3.9+ and no runtime dependencies.
It never extracts the archive or runs anything inside it.

## Quick start

Download and unzip the [latest release](https://github.com/eemaraa/archive-build-check/releases/latest).
From the tool's folder, run:

```sh
python3 -m archive_build_check /path/to/release.zip --manifest required.txt
```

Or install from a checkout with `python3 -m pip install .` and use
`archive-build-check` from your shell. On Windows, use `py -3` instead of `python3`.

Each line of `required.txt` is an exact ZIP-relative file path. Use forward
slashes, no leading slash, and no glob patterns. Blank lines and lines
beginning with `#` are ignored. Example:

```text
CMakeLists.txt
src/main.cpp
assets/logo.png
```

If the ZIP contains a wrapper folder such as `my-app-0.1.0/`, append
`--root my-app-0.1.0` or `--root auto` (all files must share one top-level
folder). This is useful for GitHub-generated source ZIPs. Check the separately
uploaded release ZIP too if that's what users are meant to download.

Append `--json` for machine-readable output. Exit codes: **0** passed,
**1** one or more file issues, **2** invalid input or unreadable ZIP.

## What it catches

- Missing required files and case-only spelling differences, even on macOS or Windows.
- [Git LFS v1 pointer](https://github.com/git-lfs/git-lfs/blob/main/docs/spec.md)
  placeholders instead of required assets.
- Duplicate or case-colliding required entries, non-regular files, and encrypted required entries.

This is a preflight, not a build or a full integrity scan. It checks only paths
on the manifest and reads the contents of small required entries to spot LFS
pointers. It does not verify the contents of large files, install dependencies,
or prove that a project builds.

## Try it

```sh
python3 examples/make_demo.py /tmp/archive-check-ok.zip
python3 -m archive_build_check /tmp/archive-check-ok.zip --manifest examples/python-build-files.txt
python3 examples/make_demo.py /tmp/archive-check-bad.zip --broken
python3 -m archive_build_check /tmp/archive-check-bad.zip --manifest examples/python-build-files.txt
```

The broken demo reports a missing manifest entry, a case mismatch, and an LFS pointer.
Its contents are synthetic; the demo ZIP isn't a buildable Python package.
Run tests with `python3 -m unittest discover -s tests -v`.

MIT licensed.
