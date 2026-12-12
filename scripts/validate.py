#!/usr/bin/env python3
"""
Corpus validation. See decisions.md §3.8, §6.2, §6.3.

Usage:
    python scripts/validate.py
    python scripts/validate.py --strict
    python scripts/validate.py --quiet
    python scripts/validate.py --root PATH
    python scripts/validate.py --expect-total-tokens 210916

Exit codes:
    0 — OK (or only warnings without --strict)
    1 — errors found (or warnings under --strict)
    2 — project root not found

Principles:
    - No hardcoded EXPECTED_TOKENS: only internal consistency across
      metadata ↔ tokens_report ↔ word_forms_report is checked.
    - Orphan texts/*.txt or word_forms/*.tsv — warning.
    - Missing texts/<id>.txt for an existing metadata row — error.
    - Derived tokens_report / word_forms_report — warning.
    - Subcorpus layout is read from subcorpora.tsv (see corpus_utils).
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import defaultdict
from pathlib import Path

from corpus_utils import load_subcorpora

# --------------------------------------------------------------- constants

HORIZONS = {
    "horizon_I":   (475, 599),
    "horizon_II":  (600, 700),
    "horizon_III": (700, 900),
    "horizon_IV":  (900, 1087),
}

GENRE_MACRO = {"legislative", "ecclesiastical", "administrative"}
GENRE_SUB = {
    "code", "edict", "capitulary", "decree",
    "treatise", "formula", "treaty", "fragment", "unclear",
}
EDITION_TYPE = {"critical", "translation", "early_print", "compilation", "unclear"}

UNIT_TYPE = {
    "article", "title", "chapter", "paragraph", "fragment", "unclear",
}

# ===== Rules specific to the current corpus =====
INSULAR_SUBCORPUS = "insular"
INSULAR_UNIT_TYPE = {"article", "unclear", "fragment"}

SPECIAL_CHECKS = {
    "LawAf_1": {
        "has_prologue": "no",
        "_reason": "prologue moved to LawAfEl",
    },
}

FORBIDDEN_NOTES = {"note", "TODO", ""}
SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_]+$")


# --------------------------------------------------------------- utilities

def load_tsv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def non_ascii(s: str) -> bool:
    return any(ord(c) > 127 for c in s)


def is_int(s: str) -> bool:
    try:
        int(s)
        return True
    except (TypeError, ValueError):
        return False


def meta_ascii_id(row: dict) -> str:
    return (row.get("doc_id_ascii") or row.get("doc_id") or "").strip()


class Result:
    def __init__(self):
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, msg: str):
        self.errors.append(msg)

    def warn(self, msg: str):
        self.warnings.append(msg)

    def section(self, name: str):
        print(f"\n=== {name} ===")


# --------------------------------------------------------------- checks

def check_identifiers(inv: list[dict], meta: list[dict], r: Result):
    r.section("IDENTIFIERS")

    inv_ids = {row["doc_id"] for row in inv if row.get("doc_id")}
    meta_ids = {row["doc_id"] for row in meta if row.get("doc_id")}

    only_inv = inv_ids - meta_ids
    only_meta = meta_ids - inv_ids
    if only_inv:
        r.error(f"doc_id only in inventory.tsv ({len(only_inv)}): "
                f"{sorted(only_inv)[:10]}")
    if only_meta:
        r.error(f"doc_id only in metadata.tsv ({len(only_meta)}): "
                f"{sorted(only_meta)[:10]}")

    inv_ascii = {row["doc_id"]: row.get("doc_id_ascii") or row["doc_id"]
                 for row in inv}
    meta_ascii = {row["doc_id"]: row.get("doc_id_ascii") or row["doc_id"]
                  for row in meta}
    for doc_id in inv_ids & meta_ids:
        if inv_ascii[doc_id] != meta_ascii[doc_id]:
            r.error(f"{doc_id}: doc_id_ascii differs "
                    f"(inventory={inv_ascii[doc_id]!r}, "
                    f"metadata={meta_ascii[doc_id]!r})")

    seen = defaultdict(list)
    for doc_id, ascii_id in meta_ascii.items():
        seen[ascii_id].append(doc_id)
    for ascii_id, docs in seen.items():
        if len(docs) > 1:
            r.error(f"doc_id_ascii={ascii_id!r} occurs in {len(docs)} documents: "
                    f"{docs}")

    for doc_id, ascii_id in meta_ascii.items():
        if non_ascii(doc_id) and doc_id == ascii_id:
            r.error(f"{doc_id}: non-ASCII doc_id without an ASCII alias")

    for doc_id, ascii_id in meta_ascii.items():
        if SAFE_ID_RE.fullmatch(doc_id) and doc_id != ascii_id:
            r.warn(f"{doc_id}: script-safe doc_id, but "
                   f"doc_id_ascii={ascii_id!r} differs")

    if not r.errors:
        print(f"  OK: {len(meta_ids)} documents, identifiers consistent")


def check_files(meta: list[dict], root: Path, subcorpora: dict, r: Result):
    r.section("FILES")

    meta_by_sub: dict[str, set[str]] = defaultdict(set)
    for row in meta:
        sub = (row.get("subcorpus") or "").strip()
        if sub in subcorpora:
            meta_by_sub[sub].add(meta_ascii_id(row))

    # 1. Every metadata row has a source .txt
    for row in meta:
        doc_id = row.get("doc_id", "")
        ascii_id = meta_ascii_id(row)
        sub = row.get("subcorpus", "")
        cfg = subcorpora.get(sub)
        if cfg is None:
            r.error(f"{doc_id}: unknown subcorpus={sub!r} "
                    f"(not in subcorpora.tsv)")
            continue
        p = root / "texts" / cfg["texts_dir"] / f"{ascii_id}.txt"
        if not p.exists():
            r.error(f"{doc_id}: missing file {p.relative_to(root)}")

    # 2. Every .txt in texts/<texts_dir>/ has a metadata row (warning)
    for sub, cfg in subcorpora.items():
        d = root / "texts" / cfg["texts_dir"]
        if not d.exists():
            r.warn(f"Folder not found: texts/{cfg['texts_dir']}/")
            continue
        for f in d.glob("*.txt"):
            if non_ascii(f.stem):
                r.error(f"texts/{cfg['texts_dir']}/{f.name}: "
                        f"non-ASCII filename")
                continue
            if f.stem not in meta_by_sub.get(sub, set()):
                r.warn(f"texts/{cfg['texts_dir']}/{f.name}: file without "
                       f"a metadata.tsv row (orphan)")

    # 3. refs.tsv (if refs_dir is set) — warning when missing
    for sub, cfg in subcorpora.items():
        refs_dir = cfg.get("refs_dir", "")
        if not refs_dir:
            continue
        refs_root = root / "texts" / refs_dir
        if not refs_root.exists():
            continue
        for row in meta:
            if row.get("subcorpus") != sub:
                continue
            doc_id = row.get("doc_id", "")
            ascii_id = meta_ascii_id(row)
            p = refs_root / f"{ascii_id}.refs.tsv"
            if not p.exists():
                r.warn(f"{doc_id}: missing {p.relative_to(root)}")

    # 4. word_forms — derived, missing = warning
    for row in meta:
        doc_id = row.get("doc_id", "")
        ascii_id = meta_ascii_id(row)
        sub = row.get("subcorpus", "")
        cfg = subcorpora.get(sub)
        if cfg is None:
            continue
        p = root / "word_forms" / cfg["word_forms_dir"] / f"{ascii_id}.tsv"
        if not p.exists():
            r.warn(f"{doc_id}: missing {p.relative_to(root)} "
                   f"(run scripts/word_forms.py)")

    # 5. word_forms orphans
    for sub, cfg in subcorpora.items():
        d = root / "word_forms" / cfg["word_forms_dir"]
        if not d.exists():
            continue
        for f in d.glob("*.tsv"):
            if non_ascii(f.stem):
                r.error(f"word_forms/{cfg['word_forms_dir']}/{f.name}: "
                        f"non-ASCII filename")
                continue
            if f.stem not in meta_by_sub.get(sub, set()):
                r.warn(f"word_forms/{cfg['word_forms_dir']}/{f.name}: "
                       f"file without a metadata.tsv row (orphan)")

    if not r.errors:
        print("  OK: files consistent (orphans, if any, are in warnings)")


def check_tokens(meta: list[dict], tokens_report: list[dict],
                 word_forms_report: list[dict], r: Result,
                 expect_total: int | None = None):
    r.section("TOKENS")

    meta_by_ascii = {meta_ascii_id(row): row for row in meta}
    tok_by_ascii = {row["doc_id"]: row for row in tokens_report}
    wf_by_ascii = {row["doc_id"]: row for row in word_forms_report}

    for doc_id, row in meta_by_ascii.items():
        tc = (row.get("token_count") or "").strip()
        if not tc:
            r.warn(f"{doc_id}: token_count empty in metadata.tsv "
                   f"(run scripts/count_tokens.py)")
            continue
        if doc_id not in tok_by_ascii:
            r.warn(f"{doc_id}: not in tokens_report.tsv "
                   f"(run scripts/count_tokens.py)")
            continue
        tt = tok_by_ascii[doc_id].get("tokens_total", "").strip()
        if tc != tt:
            r.error(f"{doc_id}: token_count={tc} != tokens_total={tt}")

    for doc_id in tok_by_ascii:
        if doc_id not in meta_by_ascii:
            r.warn(f"tokens_report.tsv: {doc_id} not in metadata.tsv "
                   f"(stale entry — re-run count_tokens.py)")

    for doc_id, tok_row in tok_by_ascii.items():
        if doc_id not in wf_by_ascii:
            r.warn(f"{doc_id}: not in word_forms_report.tsv "
                   f"(run scripts/word_forms.py)")
            continue
        tt = tok_row.get("tokens_total", "").strip()
        wt = wf_by_ascii[doc_id].get("tokens", "").strip()
        if tt != wt:
            r.error(f"{doc_id}: tokens_total={tt} != tokens={wt}")

    for doc_id in wf_by_ascii:
        if doc_id not in tok_by_ascii:
            r.warn(f"word_forms_report.tsv: {doc_id} not in tokens_report.tsv "
                   f"(stale entry — re-run word_forms.py)")

    if expect_total is not None:
        total = sum(int(row["tokens_total"]) for row in tokens_report
                    if is_int(row.get("tokens_total", "")))
        if total != expect_total:
            r.error(f"Total tokens_total={total}, expected {expect_total} "
                    f"(--expect-total-tokens)")

    if not r.errors:
        print(f"  OK: {len(tok_by_ascii)} documents, "
              f"metadata <-> tokens <-> word_forms consistent")


def check_metadata(meta: list[dict], r: Result):
    r.section("METADATA")

    for row in meta:
        doc_id = row.get("doc_id", "")
        sub = row.get("subcorpus", "")

        ds = (row.get("date_start") or "").strip()
        de = (row.get("date_end") or "").strip()
        if not (ds.isdigit() and de.isdigit()):
            r.error(f"{doc_id}: date_start/date_end are not numbers "
                    f"({ds!r}/{de!r})")
            continue
        ds_i, de_i = int(ds), int(de)
        if ds_i > de_i:
            r.error(f"{doc_id}: date_start={ds_i} > date_end={de_i}")

        horizon = (row.get("horizon") or "").strip()
        if horizon not in HORIZONS:
            r.error(f"{doc_id}: horizon={horizon!r} not in "
                    f"{sorted(HORIZONS)}")
            continue
        h_start, h_end = HORIZONS[horizon]
        if not (ds_i >= h_start and de_i <= h_end):
            matches = [h for h, (s, e) in HORIZONS.items()
                       if ds_i >= s and de_i <= e]
            if matches:
                r.error(f"{doc_id}: dates {ds_i}-{de_i} not in {horizon}, "
                        f"but in {matches}")
            else:
                r.error(f"{doc_id}: dates {ds_i}-{de_i} fall outside "
                        f"every horizon")

        pd = (row.get("period_dates") or "").strip()
        expected_pd = f"{h_start}-{h_end}"
        if pd and pd != expected_pd:
            r.error(f"{doc_id}: period_dates={pd!r}, expected {expected_pd!r}")

        gm = (row.get("genre_macro") or "").strip()
        if gm not in GENRE_MACRO:
            r.error(f"{doc_id}: genre_macro={gm!r} not in "
                    f"{sorted(GENRE_MACRO)}")

        gs = (row.get("genre_sub") or "").strip()
        if gs not in GENRE_SUB:
            r.error(f"{doc_id}: genre_sub={gs!r} not in {sorted(GENRE_SUB)}")

        ut = (row.get("unit_type") or "").strip()
        if ut not in UNIT_TYPE:
            r.error(f"{doc_id}: unit_type={ut!r} not in {sorted(UNIT_TYPE)}")
        elif sub == INSULAR_SUBCORPUS and ut not in INSULAR_UNIT_TYPE:
            r.error(
                f"{doc_id}: unit_type={ut!r} not allowed for "
                f"subcorpus={INSULAR_SUBCORPUS!r} "
                f"(expected one of {sorted(INSULAR_UNIT_TYPE)})"
            )

        et = (row.get("edition_type") or "").strip()
        if et not in EDITION_TYPE:
            r.error(f"{doc_id}: edition_type={et!r} not in "
                    f"{sorted(EDITION_TYPE)}")

        hp = (row.get("has_prologue") or "").strip()
        he = (row.get("has_epilogue") or "").strip()
        if hp not in {"yes", "no"}:
            r.error(f"{doc_id}: has_prologue={hp!r} (expected yes/no)")
        if he not in {"yes", "no"}:
            r.error(f"{doc_id}: has_epilogue={he!r} (expected yes/no)")

        spec = SPECIAL_CHECKS.get(doc_id)
        if spec:
            for field, expected in spec.items():
                if field.startswith("_"):
                    continue
                actual = (row.get(field) or "").strip()
                if actual != expected:
                    reason = spec.get("_reason", "")
                    r.error(f"{doc_id}: {field}={actual!r}, "
                            f"expected {expected!r} ({reason})")

    if not r.errors:
        print(f"  OK: {len(meta)} records, metadata valid")


def check_lexical(tokens_report: list[dict],
                  word_forms_report: list[dict], r: Result):
    r.section("LEXICAL DIVERSITY")

    tok_by_ascii = {row["doc_id"]: row for row in tokens_report}
    wf_by_ascii = {row["doc_id"]: row for row in word_forms_report}

    for doc_id, wf in wf_by_ascii.items():
        tt = tok_by_ascii.get(doc_id, {}).get("types", "")
        uf = wf.get("unique_forms", "")
        hapax = wf.get("hapax", "")

        if not (is_int(tt) and is_int(uf) and is_int(hapax)):
            continue

        tt_i, uf_i, hapax_i = int(tt), int(uf), int(hapax)

        if tt_i > uf_i:
            r.error(f"{doc_id}: types={tt_i} > unique_forms={uf_i}")
        if hapax_i > uf_i:
            r.error(f"{doc_id}: hapax={hapax_i} > unique_forms={uf_i}")

    if not r.errors:
        print("  OK: types and hapax consistent")


def check_warnings(meta: list[dict], r: Result):
    r.section("WARNINGS")

    for row in meta:
        doc_id = row.get("doc_id", "")

        et = (row.get("edition_type") or "").strip()
        if et == "unclear":
            r.warn(f"{doc_id}: edition_type=unclear — edition not identified")

        notes = (row.get("notes") or "").strip()
        if notes in FORBIDDEN_NOTES:
            r.warn(f"{doc_id}: notes placeholder ({notes!r})")

    if not r.warnings:
        print("  no warnings")


def check_variants(root: Path, r: Result):
    r.section("VARIANTS")

    path = root / "variants.tsv"
    if not path.exists():
        r.warn(f"No {path.name} in project root (used by -V/--variants)")
        return

    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        if not reader.fieldnames:
            r.error(f"{path.name}: empty file")
            return
        required = {"base_term", "variants"}
        missing = required - set(reader.fieldnames)
        if missing:
            r.error(f"{path.name}: missing columns {sorted(missing)}")
            return
        has_exact = "exact" in reader.fieldnames
        seen = set()
        n = 0
        for i, row in enumerate(reader, start=2):
            base = (row.get("base_term") or "").strip()
            if not base:
                r.error(f"{path.name}:{i}: empty base_term")
                continue
            if base in seen:
                r.error(f"{path.name}:{i}: duplicate base_term={base!r}")
            seen.add(base)

            raw = (row.get("variants") or "").strip()
            if not raw:
                r.error(f"{path.name}:{i}: {base!r}: empty variants")
                continue
            parts = [v.strip() for v in raw.split(",") if v.strip()]
            if not parts:
                r.error(f"{path.name}:{i}: {base!r}: variants could not be "
                        f"parsed")

            if has_exact:
                ex = (row.get("exact") or "no").strip().lower()
                if ex not in {"yes", "no", "true", "false", "1", "0"}:
                    r.error(
                        f"{path.name}:{i}: {base!r}: exact={ex!r} "
                        f"(expected yes/no)"
                    )
            n += 1

    if not r.errors:
        print(f"  OK: {n} base_term(s), exact and variants valid")


# --------------------------------------------------------------- main

def main() -> int:
    ap = argparse.ArgumentParser(description="Corpus validation.")
    ap.add_argument("--root", type=Path, default=None)
    ap.add_argument("--strict", action="store_true",
                    help="Warnings count as errors")
    ap.add_argument("--quiet", action="store_true",
                    help="Summary only, no sections")
    ap.add_argument("--expect-total-tokens", type=int, default=None,
                    help="Optional regression on total tokens")
    args = ap.parse_args()

    root = (args.root or Path.cwd()).resolve()
    if not (root / "inventory.tsv").exists():
        print(f"Error: {root} is not the project root (no inventory.tsv).",
              file=sys.stderr)
        return 2

    subcorpora = load_subcorpora(root)
    inv = load_tsv(root / "inventory.tsv")
    meta = load_tsv(root / "metadata.tsv")
    tokens_report = load_tsv(root / "logs" / "tokens_report.tsv")
    word_forms_report = load_tsv(root / "logs" / "word_forms_report.tsv")

    if not inv:
        print("Error: inventory.tsv is empty or unreadable.", file=sys.stderr)
        return 2
    if not meta:
        print("Error: metadata.tsv is empty or unreadable.", file=sys.stderr)
        return 2
    if not tokens_report:
        print("Warning: logs/tokens_report.tsv is empty or missing. "
              "Run scripts/count_tokens.py.", file=sys.stderr)
    if not word_forms_report:
        print("Warning: logs/word_forms_report.tsv is empty or missing. "
              "Run scripts/word_forms.py.", file=sys.stderr)

    r = Result()

    if not args.quiet:
        print(f"Root: {root}")
        print(f"subcorpora.tsv: {len(subcorpora)} subcorpus(es)")
        print(f"inventory.tsv: {len(inv)} records")
        print(f"metadata.tsv:  {len(meta)} records")
        print(f"tokens_report.tsv:       {len(tokens_report)} records")
        print(f"word_forms_report.tsv:   {len(word_forms_report)} records")

    check_identifiers(inv, meta, r)
    check_files(meta, root, subcorpora, r)
    check_metadata(meta, r)
    if tokens_report or word_forms_report:
        check_tokens(meta, tokens_report, word_forms_report, r,
                     expect_total=args.expect_total_tokens)
        check_lexical(tokens_report, word_forms_report, r)
    check_warnings(meta, r)
    check_variants(root, r)

    if not args.quiet:
        print()
        print("=== SUMMARY ===")

    n_err = len(r.errors)
    n_warn = len(r.warnings)

    if r.errors:
        print(f"\nERRORS ({n_err}):")
        for e in r.errors:
            print(f"  x {e}")

    if r.warnings:
        print(f"\nWARNINGS ({n_warn}):")
        for w in r.warnings:
            print(f"  ! {w}")

    print(f"\nTotal: {n_err} errors, {n_warn} warnings")

    if n_err == 0:
        if args.strict and n_warn > 0:
            print("Result: --strict, warnings are treated as errors")
            return 1
        print("Result: OK")
        return 0
    print("Result: errors found")
    return 1


if __name__ == "__main__":
    sys.exit(main())