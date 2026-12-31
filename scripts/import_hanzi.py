#!/usr/bin/env python3
"""Build numbered TGH entries from an explicitly supplied Unicode Unihan archive."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import zipfile


def entries(raw):
    result = {}
    characters = set()
    for line in raw.decode("utf-8-sig").splitlines():
        if "\tkTGH\t" not in line:
            continue
        match = re.fullmatch(r"U\+([0-9A-F]{4,6})\tkTGH\t2013:(\d{1,4})", line)
        if not match:
            raise ValueError("Unexpected kTGH edition or numbering; do not use dictionary page numbers")
        number, character = int(match[2]), chr(int(match[1], 16))
        if not re.fullmatch(r"[\u3400-\u4dbf\u4e00-\u9fff\U00020000-\U0003134f]", character):
            raise ValueError("kTGH entries must be actual Han characters")
        if number in result or character in characters:
            raise ValueError("Duplicate TGH number or character")
        result[number] = character
        characters.add(character)
    if set(result) != set(range(1, 8106)):
        raise ValueError("TGH requires every unique number from 1 through 8105")
    return [(number, result[number]) for number in range(1, 8106)]


def build(archive, output, version, expected_sha256):
    raw = archive.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != expected_sha256:
        raise ValueError("Unicode archive digest differs from the authorized observation")
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Declare the actual Unicode data version")
    if output.exists():
        raise ValueError("Use a new output directory")
    with zipfile.ZipFile(archive) as source:
        mappings = source.read("Unihan_OtherMappings.txt")
        if ("# Unicode Version " + version) not in mappings.decode("utf-8-sig").splitlines()[:20]:
            raise ValueError("Declared Unicode version differs from the archive header")
        values = entries(mappings)
    table = "".join("%04d\t%s\n" % item for item in values).encode("utf-8")
    output.mkdir(parents=True)
    (output / "tgh-2013.tsv").write_bytes(table)
    record = {"standard_edition": "2013", "unicode_version": version,
              "source": "https://www.unicode.org/Public/%s/ucd/Unihan.zip" % version,
              "archive_sha256": digest, "table_sha256": hashlib.sha256(table).hexdigest(),
              "property": "kTGH", "entry_count": 8105,
              "level_counts": [3500, 3000, 1605],
              "method": "Exact 2013 kTGH sequential mapping; not OCR and not kTGHZ2013 dictionary page numbers"}
    (output / "provenance.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--unihan", type=Path, required=True)
    parser.add_argument("--unicode-version", required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.unihan, args.out_dir, args.unicode_version, args.sha256), ensure_ascii=False))


if __name__ == "__main__":
    main()
