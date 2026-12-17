"""Create a small synthetic release ZIP for the README walkthrough."""
import argparse
from zipfile import ZipFile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("output")
parser.add_argument("--broken", action="store_true")
args = parser.parse_args()
base = "archive_build_check/"
with ZipFile(args.output, "x") as out:
    out.writestr(base + "__init__.py", "# Demo only\n")
    if args.broken:
        out.writestr(base + "CLI.py", "# Wrong capitalization\n")
        # Replace a required file with a pointer entry.
        out.writestr("pyproject.toml", "version https://git-lfs.github.com/spec/v1\noid sha256:" + "0" * 64 + "\nsize 123456\n")
    else:
        out.writestr(base + "__main__.py", "# Demo only\n")
        out.writestr("pyproject.toml", "# Demo only\n")
        out.writestr(base + "cli.py", "# Demo only\n")
