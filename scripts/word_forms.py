import csv
import re
import sys
from pathlib import Path
from collections import Counter, defaultdict

from corpus_utils import load_subcorpora

META_PATH = Path("metadata.tsv")
OUT_DIR = Path("word_forms")
REPORT_PATH = Path("logs/word_forms_report.tsv")

TOKEN_RE = re.compile(r"\w+", flags=re.UNICODE)


def tokenize(text: str) -> list[str]:
    return TOKEN_RE.findall(text)


def write_freq_list(path: Path, counter: Counter, total: int):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, delimiter="\t")
        writer.writerow(["rank", "form", "count", "per_10k"])
        for rank, (form, count) in enumerate(counter.most_common(), 1):
            per_10k = (count / total * 10000) if total else 0
            writer.writerow([rank, form, count, f"{per_10k:.2f}"])


def main():
    if not META_PATH.exists():
        print(f"File not found: {META_PATH}.")
        sys.exit(1)

    subcorpora = load_subcorpora(Path("."))
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    sub_counters = {sub: Counter() for sub in subcorpora}
    sub_totals = defaultdict(int)
    corpus_counter = Counter()
    corpus_total = 0

    report = []

    for sub, cfg in subcorpora.items():
        texts_dir = Path("texts") / cfg["texts_dir"]
        wf_dir = cfg["word_forms_dir"]
        if not texts_dir.exists():
            print(f"Folder not found: {texts_dir}")
            continue
        for txt in sorted(texts_dir.glob("*.txt")):
            doc_id = txt.stem
            tokens = tokenize(txt.read_text(encoding="utf-8"))
            if not tokens:
                print(f"EMPTY: {txt}")
                continue

            c = Counter(tokens)
            write_freq_list(OUT_DIR / wf_dir / f"{doc_id}.tsv", c, len(tokens))

            sub_counters[sub].update(c)
            sub_totals[sub] += len(tokens)
            corpus_counter.update(c)
            corpus_total += len(tokens)

            hapax = sum(1 for v in c.values() if v == 1)
            report.append([sub, doc_id, len(tokens), len(c), hapax])

    for sub, c in sub_counters.items():
        if c:
            write_freq_list(OUT_DIR / f"{sub}_all.tsv", c, sub_totals[sub])

    if corpus_counter:
        write_freq_list(OUT_DIR / "corpus_all.tsv", corpus_counter, corpus_total)

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with REPORT_PATH.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, delimiter="\t")
        writer.writerow(["subcorpus", "doc_id", "tokens", "unique_forms", "hapax"])
        writer.writerows(report)

    print("\n=== SUMMARY ===")
    for sub in subcorpora:
        n = sum(1 for r in report if r[0] == sub)
        if n:
            print(f"{sub}: {n} texts, {sub_totals[sub]} tokens, "
                  f"{len(sub_counters[sub])} unique forms")
    print(f"Total: {corpus_total} tokens, {len(corpus_counter)} unique forms")
    print(f"\nFiles: {OUT_DIR}/<word_forms_dir>/<doc_id>.tsv")
    print(f"Report: {REPORT_PATH}")


if __name__ == "__main__":
    main()