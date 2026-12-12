#!/usr/bin/env python3
"""
KWIC concordance for the Early Medieval Legal Texts corpus.
Examples:
python scripts/concordance.py "wergeld*" -w 5
python scripts/concordance.py "si quis" -i -s continental -n 50
python scripts/concordance.py "^werg[ei]ld\\w*$" -r -i --tsv
python scripts/concordance.py -V wergeld -i -w 7
python scripts/concordance.py -V morth -i
python scripts/concordance.py -V wergeld -i --horizon II III
-s/--subcorpus: 'both' or any key from subcorpora.tsv (dynamic).
"""
import argparse
import sys
from pathlib import Path
from corpus_utils import (
    load_metadata,
    load_doc_tokens_with_pos,
    parse_query,
    find_matches,
    load_variants,
    build_variant_pattern,
    load_subcorpora,
)


def _normalize_horizons(raw):
    """['II','III'] -> ['horizon_II','horizon_III']; None -> None."""
    if not raw:
        return None
    return [f"horizon_{h}" for h in raw]


def main():
    ap = argparse.ArgumentParser(description="KWIC concordance.")
    ap.add_argument("query", nargs="?", default=None,
                    help="token, phrase, or regex (not needed with -V)")
    ap.add_argument("-r", "--regex", action="store_true", help="query is a regex")
    ap.add_argument("-i", "--ignore-case", action="store_true")
    ap.add_argument("-w", "--window", type=int, default=5,
                    help="context width (default 5)")
    ap.add_argument("-s", "--subcorpus", default="both",
                    help="'both' or a key from subcorpora.tsv (default: both)")
    ap.add_argument("-n", "--max-hits", type=int, default=100)
    ap.add_argument("-o", "--output", help="output file (default: stdout)")
    ap.add_argument("--tsv", action="store_true",
                    help="split columns left/node/right")
    ap.add_argument("--horizon", nargs="+", choices=["I", "II", "III", "IV"],
                    help="filter by chronological horizon (may be repeated)")
    ap.add_argument("-V", "--variants", dest="variants_base", metavar="BASE",
                    help="base_term from variants.tsv")
    ap.add_argument("--variants-file", default="variants.tsv",
                    help="path to variants.tsv relative to --corpus-dir")
    ap.add_argument("--variants-exact", action="store_true",
                    help="with -V: exact variants only, no \\w* suffix")
    ap.add_argument("--corpus-dir", default=".")
    ap.add_argument("--metadata", default="metadata.tsv")
    args = ap.parse_args()

    # Load subcorpora config and validate --subcorpus
    subcorpora = load_subcorpora(Path(args.corpus_dir))
    valid_subcorpora = ["both"] + sorted(subcorpora.keys())
    if args.subcorpus not in valid_subcorpora:
        sys.stderr.write(
            f"ERR: --subcorpus={args.subcorpus!r} not in {valid_subcorpora}\n"
        )
        sys.exit(2)

    # Mutually exclusive options
    if args.variants_base and args.query:
        sys.stderr.write("ERR: specify either query or -V (not both).\n")
        sys.exit(2)
    if not args.variants_base and not args.query:
        sys.stderr.write("ERR: query or -V is required.\n")
        sys.exit(2)
    if args.variants_base and args.regex:
        sys.stderr.write("ERR: -V and -r are mutually exclusive.\n")
        sys.exit(2)

    horizons = _normalize_horizons(args.horizon)

    # Build patterns
    if args.variants_base:
        variants_path = Path(args.corpus_dir) / args.variants_file
        variants_map = load_variants(variants_path)
        if args.variants_base not in variants_map:
            sys.stderr.write(
                f"ERR: base_term '{args.variants_base}' not found in "
                f"{variants_path}.\n"
            )
            sys.exit(2)
        entry = variants_map[args.variants_base]
        exact = entry["exact"] or args.variants_exact
        pattern, regex_str = build_variant_pattern(
            args.variants_base, entry["variants"],
            ignore_case=args.ignore_case, exact=exact,
        )
        patterns = [pattern]
        sys.stderr.write(f"# variants: {args.variants_base} -> {regex_str}\n")
    else:
        patterns = parse_query(args.query, args.regex, args.ignore_case)
        if not patterns:
            sys.stderr.write("ERR: empty query.\n")
            sys.exit(2)

    metadata = load_metadata(Path(args.corpus_dir) / args.metadata)

    # Filter summary to stderr
    filter_bits = [f"subcorpus={args.subcorpus}"]
    if horizons:
        filter_bits.append(
            f"horizons={','.join(h.replace('horizon_', '') for h in horizons)}"
        )
    sys.stderr.write(f"# filter: {'; '.join(filter_bits)}\n")

    out = (
        open(args.output, "w", encoding="utf-8", newline="")
        if args.output
        else sys.stdout
    )
    try:
        total = 0
        docs_seen = 0
        for meta in metadata:
            if args.subcorpus != "both" and meta.get("subcorpus", "") != args.subcorpus:
                continue
            if horizons is not None and meta.get("horizon", "") not in horizons:
                continue

            doc_tokens = []
            doc_refs = []
            for ref, tok, _ in load_doc_tokens_with_pos(
                    meta, args.corpus_dir, subcorpora=subcorpora):
                doc_tokens.append(tok)
                doc_refs.append(ref)
            if not doc_tokens:
                continue
            docs_seen += 1

            for start, end in find_matches(doc_tokens, patterns):
                if total >= args.max_hits:
                    break
                lo = max(0, start - args.window)
                hi = min(len(doc_tokens), end + 1 + args.window)
                left = " ".join(doc_tokens[lo:start])
                node = " ".join(doc_tokens[start:end + 1])
                right = " ".join(doc_tokens[end + 1:hi])
                ref = doc_refs[start]
                if args.tsv:
                    out.write(
                        f"{meta['doc_id']}\t{ref}\t{left}\t{node}\t{right}\n"
                    )
                else:
                    out.write(
                        f"{meta['doc_id']}\t{ref}\t{left} [{node}] {right}\n"
                    )
                total += 1
                if total >= args.max_hits:
                    break
            if total >= args.max_hits:
                break
    finally:
        if args.output:
            out.close()

    if total:
        sys.stderr.write(f"{total} matches in {docs_seen} document(s).\n")
    else:
        sys.stderr.write("No matches.\n")


if __name__ == "__main__":
    main()