from __future__ import annotations

import argparse
import codecs
import re
from pathlib import Path

_UTF8_BOM = b"\xef\xbb\xbf"

# Looks for: <meta charset="utf-8"> (case-insensitive)
_META_CHARSET_RE = re.compile(
    r"<meta\b[^>]*\bcharset\s*=\s*[\"']?\s*([a-z0-9._\-]+)",
    re.IGNORECASE,
)


def _is_valid_utf8(data: bytes) -> bool:
    decoder = codecs.getincrementaldecoder("utf-8")("strict")
    try:
        decoder.decode(data, final=True)
        return True
    except UnicodeDecodeError:
        return False


def _find_meta_charset(data: bytes, *, limit: int) -> str | None:
    probe = data[:limit].decode("ascii", errors="ignore")
    match = _META_CHARSET_RE.search(probe)
    if match is None:
        return None
    return match.group(1).strip().lower()


def _insert_utf8_meta_early(data: bytes) -> bytes:
    """Prepend an early UTF-8 charset meta.

    For local-file viewing on mobile, the charset meta must appear early (within
    the first ~1KB) to be reliably honored. We therefore insert it near the very
    beginning (after BOM / doctype when present).
    """

    insert = b"<meta charset=\"utf-8\">\r\n"

    idx = 0
    if data.startswith(_UTF8_BOM):
        idx = len(_UTF8_BOM)

    # Skip leading whitespace after BOM.
    scan = idx
    while scan < len(data) and data[scan] in b" \t\r\n":
        scan += 1

    # If a doctype is present, insert right after it.
    if data[scan : scan + 9].lower() == b"<!doctype":
        end = data.find(b">", scan)
        if end != -1:
            after = end + 1
            rest = data[after:]
            needs_newline = not (rest.startswith(b"\r\n") or rest.startswith(b"\n"))
            newline = b"\r\n" if needs_newline else b""
            return data[:after] + newline + insert + data[after:]

    return data[:idx] + insert + data[idx:]


def _iter_html_files(raw_paths: list[str]) -> list[Path]:
    targets: list[Path] = []
    for raw in raw_paths:
        p = Path(raw)
        if p.is_dir():
            targets.extend(sorted(p.glob("*.html")))
        else:
            targets.append(p)
    return targets


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Check (and optionally fix) HTML files so that UTF-8 is declared early via <meta charset=\"utf-8\">. "
            "This avoids Chinese text showing as garbled when opening local HTML files on some mobile viewers."
        )
    )
    parser.add_argument("paths", nargs="+", help="HTML file paths or directories")
    parser.add_argument(
        "--fix",
        action="store_true",
        help="Modify output by inserting an early UTF-8 charset meta when missing.",
    )
    parser.add_argument(
        "--in-place",
        action="store_true",
        help="Write changes back to the original file (requires --fix).",
    )
    parser.add_argument(
        "--no-in-place",
        dest="in_place",
        action="store_false",
        help="Write <stem>.utf8.html next to the input instead of modifying in place.",
    )
    parser.set_defaults(in_place=False)
    parser.add_argument(
        "--no-backup",
        dest="backup",
        action="store_false",
        help="Do not create a .bak file when using --fix --in-place.",
    )
    parser.set_defaults(backup=True)

    args = parser.parse_args()

    targets = [p for p in _iter_html_files(args.paths) if p.suffix.lower() == ".html"]
    if not targets:
        print("No .html files found.")
        return 2

    checked = 0
    needs_fix = 0
    fixed = 0
    skipped = 0

    for path in targets:
        if not path.exists():
            print(f"[MISS] {path}")
            skipped += 1
            continue

        data = path.read_bytes()
        checked += 1

        early_charset = _find_meta_charset(data, limit=1024)
        any_charset = early_charset or _find_meta_charset(data, limit=64 * 1024)
        valid_utf8 = _is_valid_utf8(data)

        status_bits: list[str] = []
        status_bits.append("utf8" if valid_utf8 else "non-utf8?")
        if early_charset is not None:
            status_bits.append(f"meta:{early_charset}")
            status_bits.append("early")
            print(f"[OK]   {path} ({', '.join(status_bits)})")
            continue

        # Missing early meta.
        needs_fix += 1
        if any_charset is None:
            status_bits.append("meta:missing")
        else:
            status_bits.append(f"meta:{any_charset}")
            status_bits.append("late")

        if not args.fix:
            print(f"[WARN] {path} ({', '.join(status_bits)})")
            continue

        if not valid_utf8:
            print(
                f"[SKIP] {path} ({', '.join(status_bits)}) - file is not valid UTF-8; convert encoding first"
            )
            skipped += 1
            continue

        updated = _insert_utf8_meta_early(data)
        if updated == data:
            print(f"[SKIP] {path} - no change")
            skipped += 1
            continue

        if args.in_place:
            if args.backup:
                backup_path = path.with_suffix(path.suffix + ".bak")
                if not backup_path.exists():
                    backup_path.write_bytes(data)
            path.write_bytes(updated)
            print(f"[FIX]  {path} (in-place)")
        else:
            out_path = path.with_name(path.stem + ".utf8" + path.suffix)
            out_path.write_bytes(updated)
            print(f"[FIX]  {path} -> {out_path.name}")
        fixed += 1

    print(
        f"Checked {checked} file(s); {needs_fix} need early charset; fixed {fixed}; skipped {skipped}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
