import argparse
import csv
import datetime
import re
import sys
from pathlib import Path

from corpus_utils import load_subcorpora

# --- Removal patterns ---
RE_FOOTNOTE = re.compile(r"\*\).*$", re.MULTILINE)
RE_VARIANT = re.compile(r"///.*$", re.MULTILINE)
RE_ADD_MARK = re.compile(r"Add\.\s*\d+\.\s*")
RE_SINGLE_STAR = re.compile(r"(?<!\*)\*(?!\))")
RE_CYRILLIC = re.compile(r"[\u0400-\u04FF]+")
RE_LATIN_MARK = re.compile(r"^LATIN\s*$", re.MULTILINE)

RE_BRACKET_REF = re.compile(
    r"\((?:L\. Bai\.|v\. Eur\.|cfr\.|sic\b|vgl\.|tit\.|lib\.|cap\.)[^)]*\)",
    re.IGNORECASE,
)

RE_SOURCE_LINE = re.compile(
    r"^\s*\[\s*(?:Paul|CTh|Dig|CJ|Ulp|Gai|Nov|Cod|Inst|Vat|Marc|Hermog|"
    r"Callistrat|African|Papinian|Popon|Iulian|Marcian|Pomp|Sabin|Edict|"
    r"Procons|respons|sent)",
    re.IGNORECASE,
)

RE_EDITORIAL_HEADER = re.compile(
    r"^\s*\[\s*(?:Pactus|Decretio|Capitulare|Edictus|Die Kapitel)",
    re.IGNORECASE,
)

RE_TEXTUS_ABEST = re.compile(r"\[TEXTUS ABEST\]")


def log(logfile, run_id, doc_id, line_no, category, line):
    logfile.writerow([run_id, doc_id, line_no, category, line.strip()[:200]])


def clean_text(doc_id, text, logfile, run_id):
    lines = text.split("\n")
    cleaned = []

    for i, line in enumerate(lines, start=1):
        original = line

        if RE_LATIN_MARK.match(line):
            log(logfile, run_id, doc_id, i, "removed_latin_mark", original)
            continue

        if RE_SOURCE_LINE.match(line):
            log(logfile, run_id, doc_id, i, "removed_source_ref", original)
            continue

        if RE_EDITORIAL_HEADER.match(line):
            log(logfile, run_id, doc_id, i, "removed_editorial_header", original)
            continue

        line = RE_FOOTNOTE.sub("", line)
        line = RE_VARIANT.sub("", line)
        line = RE_ADD_MARK.sub(" ", line)
        line = RE_SINGLE_STAR.sub("", line)
        line = RE_BRACKET_REF.sub("", line)

        if RE_CYRILLIC.search(line):
            log(logfile, run_id, doc_id, i, "removed_cyrillic", original)
            line = RE_CYRILLIC.sub("", line)

        line = RE_TEXTUS_ABEST.sub("[lacuna]", line)

        for m in re.finditer(r"\[([^\]]+)\]", line):
            content = m.group(1)
            if len(content.split()) >= 4:
                log(logfile, run_id, doc_id, i, "check_bracket_long", m.group(0))

        if "…" in line or "..." in line:
            log(logfile, run_id, doc_id, i, "lacuna", line)

        line = re.sub(r"[ \t]+", " ", line).strip()

        if line:
            cleaned.append(line)

    merged = []
    for j, line in enumerate(cleaned, start=1):
        if not merged:
            merged.append(line)
            continue
        prev = merged[-1]
        if line[:1].islower():
            if prev.rstrip().endswith((".", ":", ";")):
                log(logfile, run_id, "?", j, "suspicious_merge",
                    f"{prev[-40:]} || {line[:40]}")
            merged[-1] = prev + " " + line
        else:
            merged.append(line)

    return "\n".join(merged)


def load_metadata_docs(meta_path: Path, subcorpus: str) -> set[str]:
    """Set of doc_id_ascii (or doc_id) for the given subcorpus."""
    docs: set[str] = set()
    if not meta_path.exists():
        return docs
    with meta_path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            if row.get("subcorpus") != subcorpus:
                continue
            ascii_id = (row.get("doc_id_ascii") or row.get("doc_id") or "").strip()
            if ascii_id:
                docs.add(ascii_id)
    return docs


def main():
    ap = argparse.ArgumentParser(description="Clean Latin texts.")
    ap.add_argument("--subcorpus", default="continental",
                    help="Subcorpus name as used in subcorpora.tsv and "
                         "metadata.tsv (default: continental)")
    ap.add_argument("--raw-dir", default=None,
                    help="Directory with source files (default: from subcorpora.tsv)")
    ap.add_argument("--out-dir", default=None,
                    help="Directory for cleaned files (default: texts/<texts_dir>)")
    ap.add_argument("--metadata", default="metadata.tsv")
    ap.add_argument("--log", default="logs/clean_latin_log.tsv",
                    help="Log path (append mode by default)")
    ap.add_argument("--force", action="store_true",
                    help="Overwrite ALL existing files in out-dir")
    ap.add_argument("--only", nargs="+", metavar="DOC_ID",
                    help="Overwrite only the listed doc_ids")
    args = ap.parse_args()

    subcorpora = load_subcorpora(Path("."))
    if args.subcorpus not in subcorpora:
        print(f"ERROR: subcorpus={args.subcorpus!r} not in subcorpora.tsv "
              f"(available: {sorted(subcorpora)})")
        sys.exit(1)
    cfg = subcorpora[args.subcorpus]
    texts_dir = cfg["texts_dir"]

    if args.raw_dir:
        raw_dir = Path(args.raw_dir)
    elif cfg.get("raw_dir"):
        raw_dir = Path(cfg["raw_dir"])
    else:
        raw_dir = Path("texts") / texts_dir / f"{texts_dir}_raw"

    out_dir = Path(args.out_dir) if args.out_dir else Path("texts") / texts_dir
    log_path = Path(args.log)
    meta_path = Path(args.metadata)

    if not raw_dir.exists():
        print(f"ERROR: source directory not found: {raw_dir}")
        print("  Specify --raw-dir or set raw_dir in subcorpora.tsv.")
        sys.exit(1)

    out_dir.mkdir(parents=True, exist_ok=True)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    meta_docs = load_metadata_docs(meta_path, args.subcorpus)
    has_metadata = meta_path.exists()

    if not has_metadata:
        print(f"WARNING: {meta_path} not found — skipping metadata check.")
    elif not meta_docs:
        print(f"WARNING: no records with subcorpus={args.subcorpus} in {meta_path}.")

    run_id = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    log_exists = log_path.exists()

    processed = skipped_existing = warned_no_meta = 0

    with log_path.open("a", encoding="utf-8", newline="") as lf:
        writer = csv.writer(lf, delimiter="\t")
        if not log_exists:
            writer.writerow(["run_id", "doc_id", "line", "category", "content"])

        for raw in sorted(raw_dir.glob("*.txt")):
            doc_id = raw.stem
            out_path = out_dir / f"{doc_id}.txt"

            if args.only and doc_id not in args.only:
                continue

            if has_metadata and doc_id not in meta_docs:
                writer.writerow([run_id, doc_id, 0, "warn_no_metadata", ""])
                print(f"WARN: {doc_id} — no record in metadata.tsv "
                      f"(subcorpus={args.subcorpus}). The file will be created "
                      f"but will not be included in analysis until the record "
                      f"is added.")
                warned_no_meta += 1

            if out_path.exists() and not args.force and not args.only:
                writer.writerow([run_id, doc_id, 0, "skipped_exists", str(out_path)])
                print(f"SKIP: {out_path} already exists (manual edits preserved); "
                      f"to overwrite: --force or --only {doc_id}")
                skipped_existing += 1
                continue

            text = raw.read_text(encoding="utf-8")
            cleaned = clean_text(doc_id, text, writer, run_id)
            out_path.write_text(cleaned, encoding="utf-8")
            writer.writerow([run_id, doc_id, 0, "written", str(out_path)])
            print(f"Processed: {doc_id} -> {out_path}")
            processed += 1

    print(f"\nSummary: processed={processed}, "
          f"skipped (already exist)={skipped_existing}, "
          f"warned (no metadata)={warned_no_meta}")


if __name__ == "__main__":
    main()