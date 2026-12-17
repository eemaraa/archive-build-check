"""Read ZIP metadata and bounded LFS candidate files without extraction."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import stat
import sys
import zipfile
import zlib


LFS_LIMIT = 1024
LFS_VERSIONS = {
    b"version https://git-lfs.github.com/spec/v1",
    b"version https://hawser.github.com/spec/v1",
}
DRIVE = re.compile(r"^[A-Za-z]:")


def valid_path(path):
    return (
        bool(path)
        and not DRIVE.match(path)
        and not any(part in ("", ".", "..") for part in path.split("/"))
        and not any(ord(ch) < 32 or ord(ch) == 127 or ch == "\\" for ch in path)
    )


def manifest_paths(file):
    paths = []
    seen = set()
    for line_no, line in enumerate(file.read_text(encoding="utf-8-sig").splitlines(), 1):
        path = line.strip()
        if not path or path.startswith("#"):
            continue
        if not valid_path(path):
            raise ValueError(f"invalid relative path on manifest line {line_no}: {path!r}")
        if path not in seen:
            paths.append(path)
            seen.add(path)
    if not paths:
        raise ValueError("manifest has no required paths")
    return paths


def lfs_pointer(data):
    lines = data.splitlines()
    if len(lines) < 3 or lines[0] not in LFS_VERSIONS:
        return False
    return bool(
        re.fullmatch(rb"oid sha256:[0-9a-f]{64}", lines[-2])
        and re.fullmatch(rb"size [0-9]+", lines[-1])
        and all(re.fullmatch(rb"ext-[0-9]+-[^ ]+ [^ ]+", line) for line in lines[1:-2])
    )


def regular(info):
    mode = stat.S_IFMT(info.external_attr >> 16) if info.create_system == 3 else 0
    return not info.is_dir() and not (info.external_attr & 0x10) and mode in (0, stat.S_IFREG)


def inspect(archive, paths, root):
    entries = defaultdict(list)
    folded = defaultdict(list)
    with zipfile.ZipFile(archive) as package:
        files = [info for info in package.infolist() if not info.is_dir()]
        if root == "auto":
            tops = {info.filename.split("/", 1)[0] for info in files}
            if not files or len(tops) != 1 or any("/" not in info.filename for info in files):
                raise ValueError("--root auto needs all files under a single top-level folder")
            root = tops.pop()
        if root and not valid_path(root):
            raise ValueError(f"invalid archive root: {root!r}")
        prefix = root + "/" if root else ""
        for info in files:
            name = info.filename
            if name != info.orig_filename or not name.startswith(prefix):
                continue
            relative = name[len(prefix):]
            if valid_path(relative):
                entries[relative].append(info)
                folded[relative.casefold()].append(relative)
        issues = []
        for path in paths:
            exact = entries.get(path, [])
            similar = sorted(set(folded[path.casefold()]) - {path})
            issue = {"path": path}
            if not exact:
                if similar:
                    issues.append(dict(issue, code="case-mismatch", found=similar))
                else:
                    issues.append(dict(issue, code="missing"))
                continue
            if len(exact) != 1:
                issues.append(dict(issue, code="duplicate-entry", count=len(exact)))
                continue
            if similar:
                issues.append(dict(issue, code="case-collision", found=similar))
            info = exact[0]
            if not regular(info):
                issues.append(dict(issue, code="not-a-file"))
                continue
            if info.flag_bits & 1:
                issues.append(dict(issue, code="encrypted-entry"))
                continue
            if info.file_size < LFS_LIMIT:
                with package.open(info) as member:
                    data = member.read(LFS_LIMIT)
                if lfs_pointer(data):
                    issues.append(dict(issue, code="git-lfs-pointer"))
    return {"ok": not issues, "root": root, "checked": len(paths), "issues": issues}


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="archive-build-check", description=__doc__,
    )
    parser.add_argument("archive", type=Path, help="ZIP file to check")
    parser.add_argument("--manifest", required=True, type=Path, help="UTF-8 list of required files")
    parser.add_argument("--root", default="", help="folder inside the ZIP, or auto for one shared wrapper")
    parser.add_argument("--json", action="store_true", help="print a machine-readable report")
    args = parser.parse_args(argv)
    try:
        report = inspect(args.archive, manifest_paths(args.manifest), args.root)
    except (OSError, ValueError, RuntimeError, NotImplementedError, zipfile.BadZipFile, zlib.error, EOFError) as exc:
        if args.json:
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=True))
        else:
            print(f"archive-build-check: {ascii(str(exc))}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=True))
    elif report["ok"]:
        print(f"PASS: {report['checked']} required file(s) found.")
    else:
        for issue in report["issues"]:
            match = f" (found {ascii(issue['found'])})" if "found" in issue else ""
            print(f"{issue['code']}: {ascii(issue['path'])}{match}")
        print(f"FAIL: {len(report['issues'])} issue(s) across {report['checked']} required file(s).")
    return 0 if report["ok"] else 1
