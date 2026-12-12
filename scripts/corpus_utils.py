"""
Shared utilities for corpus scripts.
Tokenization: \w+ (matches count_tokens.py).
Directory layout is read from subcorpora.tsv (with fallback to
DEFAULT_SUBCORPORA). load_subcorpora is cached per absolute root path
for the lifetime of a single CLI run.
"""
import csv
import re
import sys
from pathlib import Path

TOKEN_RE = re.compile(r"\w+", re.UNICODE)

VALID_HORIZONS = {"horizon_I", "horizon_II", "horizon_III", "horizon_IV"}

DEFAULT_SUBCORPORA = {
    "insular": {
        "texts_dir": "anglo_saxon",
        "word_forms_dir": "insular",
        "refs_dir": "anglo_saxon/refs",
        "raw_dir": "",
    },
    "continental": {
        "texts_dir": "continental",
        "word_forms_dir": "continental",
        "refs_dir": "",
        "raw_dir": "texts/continental/continental_raw",
    },
}

_SUBCORPORA_CACHE: dict[str, dict] = {}


def load_subcorpora(root=None) -> dict:
    """
    Load subcorpora.tsv from <root>/subcorpora.tsv.
    Result is cached per absolute root path.
    Returns dict: {subcorpus: {texts_dir, word_forms_dir, refs_dir, raw_dir}}.
    """
    root = Path(root) if root else Path(".")
    try:
        key = str(root.resolve())
    except OSError:
        key = str(root)

    if key in _SUBCORPORA_CACHE:
        return _SUBCORPORA_CACHE[key]

    p = root / "subcorpora.tsv"
    if not p.exists():
        sys.stderr.write(
            f"WARN: {p} not found, using built-in defaults.\n"
        )
        result = {k: dict(v) for k, v in DEFAULT_SUBCORPORA.items()}
        _SUBCORPORA_CACHE[key] = result
        return result

    out = {}
    with p.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        for row in reader:
            sub = (row.get("subcorpus") or "").strip()
            if not sub:
                continue
            out[sub] = {
                "texts_dir": (row.get("texts_dir") or "").strip(),
                "word_forms_dir": (row.get("word_forms_dir") or sub).strip(),
                "refs_dir": (row.get("refs_dir") or "").strip(),
                "raw_dir": (row.get("raw_dir") or "").strip(),
            }

    if not out:
        sys.stderr.write(
            f"WARN: {p} is empty, using built-in defaults.\n"
        )
        out = {k: dict(v) for k, v in DEFAULT_SUBCORPORA.items()}

    _SUBCORPORA_CACHE[key] = out
    return out


# ---------------------------------------------------------------------------
# Metadata / texts
# ---------------------------------------------------------------------------
def load_metadata(meta_path):
    """Load metadata.tsv as a list of dicts (rows)."""
    rows = []
    with open(meta_path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            rows.append(row)
    return rows


def tokenize(text):
    """Return a list of (token, start, end)."""
    return [(m.group(), m.start(), m.end()) for m in TOKEN_RE.finditer(text)]


def _load_refs_tsv(refs_path):
    """Load refs.tsv (source_ref, text). Return a list of pairs or None."""
    if not refs_path.exists():
        return None
    with open(refs_path, encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, delimiter="\t")
        try:
            header = next(reader)
        except StopIteration:
            return None
        try:
            ref_idx = header.index("source_ref")
            text_idx = header.index("text")
        except ValueError:
            sys.stderr.write(
                f"WARN: {refs_path} has no source_ref/text columns — "
                f"falling back to line numbers\n"
            )
            return None
        rows = []
        for row in reader:
            if len(row) <= max(ref_idx, text_idx):
                continue
            ref = row[ref_idx].strip()
            text = row[text_idx]
            if not ref or ref.lower() == "none" or not text.strip():
                continue
            rows.append((ref, text))
    return rows


def load_doc_tokens_with_pos(doc_meta, corpus_dir, subcorpora=None):
    """
    Yield (ref, token, pos) for a single document.
    Paths and refs come from the subcorpora config.
    Preference order:
       1. texts/<refs_dir>/<doc_id_ascii>.refs.tsv
       2. texts/<texts_dir>/<doc_id_ascii>.txt   (ref = "line N")
    """
    if subcorpora is None:
        subcorpora = load_subcorpora(Path(corpus_dir))

    subcorpus = doc_meta.get("subcorpus", "")
    doc_id = (doc_meta.get("doc_id_ascii") or doc_meta.get("doc_id") or "").strip()
    if not doc_id:
        sys.stderr.write(f"WARN: empty doc_id in record {doc_meta!r}\n")
        return
    if subcorpus not in subcorpora:
        sys.stderr.write(
            f"WARN: unknown subcorpus={subcorpus!r} for {doc_id}\n"
        )
        return

    cfg = subcorpora[subcorpus]
    texts_dir = cfg["texts_dir"]
    refs_dir = cfg.get("refs_dir", "")

    base = Path(corpus_dir) / "texts" / texts_dir
    txt_path = base / f"{doc_id}.txt"
    refs_path = None
    if refs_dir:
        refs_path = Path(corpus_dir) / "texts" / refs_dir / f"{doc_id}.refs.tsv"

    pos = 0
    if refs_path is not None:
        rows = _load_refs_tsv(refs_path)
        if rows is not None:
            for ref, text in rows:
                for tok, _, _ in tokenize(text):
                    yield ref, tok, pos
                    pos += 1
            return
    if txt_path.exists():
        with open(txt_path, encoding="utf-8") as f:
            for lineno, line in enumerate(f, 1):
                for tok, _, _ in tokenize(line):
                    yield f"line {lineno}", tok, pos
                    pos += 1
        return
    sys.stderr.write(
        f"WARN: no file for {doc_id} "
        f"(looked for {refs_path or '-'} and {txt_path})\n"
    )


def iter_docs(metadata, corpus_dir, subcorpus="both", horizons=None,
              subcorpora=None):
    """
    Yield (doc_meta, tokens), where tokens is a list of strings.
    subcorpus: 'both' | any key from subcorpora
    horizons:  list like ['horizon_I', 'horizon_II'] or None
    """
    if subcorpora is None:
        subcorpora = load_subcorpora(Path(corpus_dir))
    for meta in metadata:
        if subcorpus != "both" and meta.get("subcorpus", "") != subcorpus:
            continue
        if horizons is not None:
            h = meta.get("horizon", "")
            if h not in horizons:
                continue
        tokens = [tok for _, tok, _ in
                  load_doc_tokens_with_pos(meta, corpus_dir, subcorpora)]
        yield meta, tokens


# ---------------------------------------------------------------------------
# Query parsing and matching
# ---------------------------------------------------------------------------
def parse_query(query, use_regex=False, ignore_case=False):
    """
    Parse a search query.
    Without -r: space separates a phrase; '*' is glob; match whole word.
    With -r:  space separates the phrase into positions; each is a regex.
    """
    flags = re.IGNORECASE if ignore_case else 0
    parts = query.split()
    if not parts:
        return []
    patterns = []
    for part in parts:
        if use_regex:
            patterns.append(re.compile(part, flags))
        elif "*" in part:
            regex = "^" + ".*".join(re.escape(x) for x in part.split("*")) + "$"
            patterns.append(re.compile(regex, flags))
        else:
            patterns.append(re.compile("^" + re.escape(part) + "$", flags))
    return patterns


def find_matches(tokens, patterns):
    """Yield (start, end_inclusive) for each phrase match."""
    n = len(tokens)
    L = len(patterns)
    if L == 0:
        return
    for i in range(n - L + 1):
        if all(patterns[j].match(tokens[i + j]) for j in range(L)):
            yield i, i + L - 1


# ---------------------------------------------------------------------------
# Variants (variants.tsv)
# ---------------------------------------------------------------------------
def load_variants(path):
    """Load variants.tsv: base_term, variants, exact (optional)."""
    p = Path(path)
    if not p.exists():
        return {}
    variants = {}
    with open(p, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        if reader.fieldnames is None or "base_term" not in reader.fieldnames:
            sys.stderr.write(
                f"WARN: {p} has no base_term column — variants not loaded\n"
            )
            return {}
        for row in reader:
            base = (row.get("base_term") or "").strip()
            raw = (row.get("variants") or "").strip()
            exact_str = (row.get("exact") or "no").strip().lower()
            exact = exact_str in ("yes", "true", "1")
            if not base or not raw:
                continue
            vs = [v.strip() for v in raw.split(",") if v.strip()]
            if vs:
                variants[base] = {"variants": vs, "exact": exact}
    return variants


def build_variant_pattern(base, variants, ignore_case=False, exact=False):
    """Build ^(?:v1|v2|...)\\w*$ (exact=False) or ^(?:v1|v2|...)$ (exact=True)."""
    if not variants:
        raise ValueError(f"Empty variant list for {base!r}")
    alt = "|".join(re.escape(v) for v in variants)
    if exact:
        regex = rf"^(?:{alt})$"
    else:
        regex = rf"^(?:{alt})\w*$"
    flags = re.IGNORECASE if ignore_case else 0
    return re.compile(regex, flags), regex