import csv
import re
import sys
from pathlib import Path
from collections import defaultdict

from corpus_utils import load_subcorpora

META_PATH = Path("metadata.tsv")
REPORT_PATH = Path("logs/tokens_report.tsv")

TOKEN_RE = re.compile(r"\w+", flags=re.UNICODE)
ALPHA_RE = re.compile(r"[^\W\d_]+", flags=re.UNICODE)


def count_tokens(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    tokens_all = TOKEN_RE.findall(text)
    tokens_alpha = ALPHA_RE.findall(text)
    types = {t.lower() for t in tokens_alpha}
    return {
        "tokens_total": len(tokens_all),
        "tokens_alpha": len(tokens_alpha),
        "types": len(types),
        "chars": len(text),
    }


def load_metadata(path: Path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        rows = list(reader)
        fieldnames = list(reader.fieldnames or [])
    if "token_count" not in fieldnames:
        fieldnames.append("token_count")
        for r in rows:
            r.setdefault("token_count", "")
    return rows, fieldnames


def save_metadata(path: Path, rows, fieldnames):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f, delimiter="\t", fieldnames=fieldnames, quoting=csv.QUOTE_MINIMAL
        )
        writer.writeheader()
        writer.writerows(rows)


def main():
    if not META_PATH.exists():
        print(f"File not found: {META_PATH}. Create metadata.tsv first.")
        sys.exit(1)

    subcorpora = load_subcorpora(Path("."))
    rows, fieldnames = load_metadata(META_PATH)

    report = []
    updated_by_sub = defaultdict(int)
    missing = []
    unknown_sub = []
    fell_back = []

    for row in rows:
        doc_id = (row.get("doc_id") or "").strip()
        if not doc_id:
            continue

        doc_ascii = (row.get("doc_id_ascii") or doc_id).strip() or doc_id
        subcorpus = (row.get("subcorpus") or "").strip()

        if subcorpus not in subcorpora:
            unknown_sub.append(f"{doc_id} ({subcorpus or 'empty'})")
            continue

        texts_dir = subcorpora[subcorpus]["texts_dir"]
        base = Path("texts") / texts_dir
        txt_path = base / f"{doc_ascii}.txt"
        if not txt_path.exists():
            fallback = base / f"{doc_id}.txt"
            if fallback.exists():
                txt_path = fallback
                fell_back.append(f"{doc_ascii} -> {txt_path}")
            else:
                missing.append(f"{doc_ascii} (doc_id={doc_id}) -> {txt_path}")
                print(f"NO FILE: {txt_path}")
                continue

        stats = count_tokens(txt_path)
        row["token_count"] = str(stats["tokens_total"])
        updated_by_sub[subcorpus] += 1
        report.append([
            subcorpus, doc_ascii,
            stats["tokens_total"], stats["tokens_alpha"],
            stats["types"], stats["chars"],
        ])

    save_metadata(META_PATH, rows, fieldnames)

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with REPORT_PATH.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, delimiter="\t")
        writer.writerow([
            "subcorpus", "doc_id", "tokens_total",
            "tokens_alpha", "types", "chars",
        ])
        writer.writerows(report)

    print("\n=== SUMMARY ===")
    totals = defaultdict(int)
    for r in report:
        totals[r[0]] += r[2]
    for sub, n in updated_by_sub.items():
        print(f"{sub}: updated {n} texts, {totals[sub]} tokens total")
    print(f"Total tokens: {sum(totals.values())}")

    if unknown_sub:
        print("\nUnknown subcorpus (not in subcorpora.tsv):")
        for u in unknown_sub:
            print(f"  {u}")

    if fell_back:
        print("\nFound under old name (doc_id), not doc_id_ascii:")
        for fb in fell_back:
            print(f"  {fb}")
        print("  Check: files in texts/<texts_dir>/ have not been renamed yet.")

    if missing:
        print("\nSkipped (file not found under doc_id_ascii or doc_id):")
        for m in missing:
            print(f"  {m}")


if __name__ == "__main__":
    main()