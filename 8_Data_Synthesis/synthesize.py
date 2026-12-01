#!/usr/bin/env python3
"""
Data synthesis for the revised SLR (main2.tex).

Reads the outputs of the previous steps and regenerates, for the paper:
  - _generated2/numbers.tex   LaTeX macros with every number quoted in the text
  - _generated2/*.tex         tables
  - Analysis_and_Visualization/data/*.csv     data behind each figure
  - Analysis_and_Visualization/tables/*.tex   tables and numbers (also copied to _generated2/)
  - Analysis_and_Visualization/figures/*.pdf  figures, drawn by Analysis_and_Visualization/scripts/plot_figures.py
                                              (also copied to _figures2/)
  - slr2.bib                  bibliography of the analysed studies (keys stable w.r.t. the old slr.bib)
  - stats.json                everything computed, for checking

Inputs (repository):
  7_Data_Extraction/extraction_results.json   one record per primary study (incl. industrial collaboration)
  7_Data_Extraction/DataExtraction.xlsx       final set (PS + SLR/RW)
  7_Data_Extraction/PostQualityAppraisal.xlsx IDQ / FDQ
  6_Quality_Appraisal/...                     funnel reconstruction

Usage:
    python3 synthesize.py <paper_dir>
"""

import collections
import json
import math
import re
import sys
from pathlib import Path

import openpyxl

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "7_Data_Extraction"))
from create_data_extraction_xlsx import parse_bib, norm  # noqa: E402

EXTRACTION = REPO / "7_Data_Extraction" / "extraction_results.json"
DE_XLSX = REPO / "7_Data_Extraction" / "DataExtraction.xlsx"
POST_XLSX = REPO / "7_Data_Extraction" / "PostQualityAppraisal.xlsx"
QA_XLSX = REPO / "6_Quality_Appraisal" / "QualityAppraisal.xlsx"
QA_BIB = REPO / "6_Quality_Appraisal" / "QualityAppraisal_WithIDQ.bib"
TO_DELETE = REPO / "6_Quality_Appraisal" / "papers_to_delete.txt"
# authors missing in the bibliographic records (Crossref by DOI, or first page of the pdf)
# clean metadata rebuilt from Crossref / by hand (fix_bib.py), keyed by normalised title
BIB_CANONICAL = {}
for _f in ("bib_canonical.json",):
    _p = Path(__file__).resolve().parent / _f
    if _p.exists():
        BIB_CANONICAL.update(json.loads(_p.read_text(encoding="utf-8")))
FIELD_ORDER = ["author", "title", "journal", "booktitle", "series", "volume", "number", "articleno", "pages", "publisher", "year", "doi"]


def canonical_entry(t, key):
    c = BIB_CANONICAL[t]
    f = c["fields"]
    body = ",\n".join(f"  {k} = {{{f[k]}}}" for k in FIELD_ORDER if f.get(k))
    return f"@{c['type']}{{{key},\n{body}\n}}\n"


MISSING_AUTHORS = json.loads((Path(__file__).resolve().parent / "missing_authors.json").read_text(encoding="utf-8"))

STREAMS = ["minimization", "selection", "prioritization"]
STREAM_LABEL = {"minimization": "TSM", "selection": "TCS", "prioritization": "TCP"}

# ---------------------------------------------------------------- taxonomy
ORIGINAL = {
    "prioritization": ["Coverage-Based", "Model-Based", "Requirement-Based", "Probability-Based",
                       "Distribution-Based", "Human-Based (Clustering)", "Human-Based (Non-Clustering)",
                       "History-Based", "Cost-Aware", "Others"],
    "minimization": ["Coverage-Based", "Delta-based", "Context-based", "Logic-based", "Invariant-based",
                     "Requirement-Based", "Model-Based", "Cost-Aware"],
    "selection": ["Integer Programming", "Data-flow analysis-based", "Symbolic execution", "Dynamic-slicing",
                  "Graph-walk", "Textual-difference", "SDG slicing", "Path analysis", "Modification-based",
                  "Firewall-based", "Cluster identification", "Design-based"],
}
ALL_ORIGINAL = set(c for v in ORIGINAL.values() for c in v)
NEW_CLASSES = ["Similarity-based", "Risk-based", "Information Retrieval-based", "Combinatorial-based",
               "Input-based", "Location-based"]

# ---------------------------------------------------------------- algorithm families
FAMILY_ORDER = ["Heuristic / greedy", "Meta-heuristic", "Exact / math. programming", "Program analysis",
                "Statistical / probabilistic", "Fuzzy logic", "Clustering", "IR / NLP", "Machine learning",
                "Deep learning", "Reinforcement learning", "LLM", "Other"]
AI_FAMILIES = {"Clustering", "IR / NLP", "Machine learning", "Deep learning", "Reinforcement learning", "LLM",
               "Fuzzy logic", "Statistical / probabilistic"}
LEARNING_FAMILIES = {"Machine learning", "Deep learning", "Reinforcement learning", "LLM"}
FAMILY_HEADS = [
    (r"^deep reinforcement learning", "Reinforcement learning"),
    (r"^reinforcement learning", "Reinforcement learning"),
    (r"^deep learning", "Deep learning"),
    (r"^meta-learning", "Machine learning"),
    (r"^machine learning", "Machine learning"),
    (r"^llm", "LLM"),
    (r"^meta-heuristic", "Meta-heuristic"),
    (r"^heuristic", "Heuristic / greedy"),
    (r"^(weighted sum|edit distance|metric-based|adaptive random|rule-based)", "Heuristic / greedy"),
    (r"^exact", "Exact / math. programming"),
    (r"^program analysis", "Program analysis"),
    (r"^statistical", "Statistical / probabilistic"),
    (r"^fuzzy", "Fuzzy logic"),
    (r"^(information retrieval|nlp)", "IR / NLP"),
    (r"^clustering", "Clustering"),
    (r"^ontology", "Other"),
]


def split_top(s, seps="+"):
    parts, depth, cur = [], 0, ""
    for ch in s:
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        if ch in seps and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    return [p.strip() for p in parts if p.strip()]


FALLBACK = [
    (r"genetic|nsga|swarm|colony|\\bbee\\b|evolution|annealing|cuckoo|harmony|\\bbat\\b|whale|firefly|tabu|clonal", "Meta-heuristic"),
    (r"lstm|neural|deep|cnn|transformer", "Deep learning"),
    (r"reinforcement|q-learning|bandit", "Reinforcement learning"),
    (r"machine learning|regression|forest|svm|classifier|boost|ripper|c4\\.5|learning", "Machine learning"),
    (r"cluster|k-means|c-means", "Clustering"),
    (r"tf-idf|nlp|word2vec|\\blsi\\b|semantic|text", "IR / NLP"),
    (r"fuzzy", "Fuzzy logic"),
    (r"probab|markov|bayes", "Statistical / probabilistic"),
    (r"integer|\\bilp\\b|\\bsat\\b|smt|constraint|dynamic programming", "Exact / math. programming"),
    (r"slic|call graph|data-flow|dependen|static analysis|dynamic analysis|diff", "Program analysis"),
]


def families(value):
    out = []
    if value.strip().lower() == "no proposed method":
        return out
    for part in split_top(value, "+"):
        low = part.lower().strip()
        if low.startswith("hybrid:"):
            out += families(part.split(":", 1)[1])
            continue
        if low.startswith("hybrid"):
            inner = part[part.find("(") + 1: part.rfind(")")] if "(" in part else part
            out += families(inner)
            continue
        head = re.split(r"[(\[:;,]", low)[0].strip()
        for pat, fam in FAMILY_HEADS:
            if re.search(pat, head):
                out.append(fam)
                break
        else:
            for pat, fam in FALLBACK:
                if re.search(pat, low):
                    out.append(fam)
                    break
            else:
                out.append("Heuristic / greedy" if re.search(r"heuristic|greedy|rule|scor|match|count|weight|rank|order|similar|distance", low) else "Other")
    if re.search(r"\\bLLM|GPT|large language model", value):
        out.append("LLM")
    return list(dict.fromkeys(out))


AI_MODEL_PATTERNS = [
    ("Random Forest", r"random[- ]forest|\bRF\b"), ("SVM / RankSVM", r"\bSVM|support vector|ranksvm|svm ?rank"),
    ("Decision tree", r"decision tree|\bC4\.5|\bJ48"), ("Logistic regression", r"logistic regression"),
    ("Gradient boosting (XGBoost, MART, LambdaMART)", r"xgboost|gradient boost|gboost|lambdamart|\bMART\b|gbrt|adaboost|rankboost"),
    ("k-NN", r"\bk-?nn\b|nearest neighbo"), ("Naive Bayes", r"naive bayes"),
    ("Feed-forward neural network / MLP", r"\bANN\b|feed-?forward|multi-?layer perceptron|\bMLP\b|neural[- ]network"),
    ("LSTM / RNN", r"lstm|\bRNN\b|recurrent"), ("CNN", r"\bCNN\b|convolution"),
    ("Transformer / BERT / attention", r"transformer|bert\b|attention"), ("Graph neural network", r"\bGNN\b|graph neural"),
    ("Q-learning / DQN", r"q-learning|\bDQN\b|deep q"), ("Policy-gradient RL (A2C, PPO, TRPO)", r"\bA2C\b|\bPPO\b|\bTRPO\b|actor-critic"),
    ("Multi-armed bandit", r"bandit|\bUCB\b"), ("RETECS-style agent", r"retecs"),
    ("LLM (GPT family)", r"\bGPT|chatgpt|\bLLM"),
    ("k-means / fuzzy c-means", r"k-means|c-means|kmeans"), ("Hierarchical / agglomerative clustering", r"hierarchical|agglomerative"),
    ("Bayesian network / Markov model", r"bayesian network|markov|\bHMM\b"),
    ("LSI / topic models / TF-IDF", r"\bLSI\b|latent semantic|topic model|\bLDA\b|tf-idf"),
    ("Word embeddings (Word2Vec, Doc2Vec)", r"word2vec|doc2vec|embedding"),
]

# ---------------------------------------------------------------- metrics
METRIC_RULES = [  # (category, regex) first match wins
    ("Statistical test / effect size", r"anova|mann-?whitney|tukey|wilcoxon|kruskal|friedman|t-test|f-test|chi-squared|vargha|cliff|cohen|effect size|p-value|rank-biserial|w-test|kendall|multiple comparison|welch"),
    ("MO quality indicator", r"hypervolume|\bhv\b|\bigd\b|generational distance|pareto front|non-dominated|spread\b(?!ing)|c-metric|epsilon indicator"),
    ("APFDc (cost-cognizant)", r"apfd ?c\b|apfdc|\bapfd_?ta|apwfd|cost-cognizant|apfd on severe|eapwc"),
    ("APFD and variants", r"apfd|\bapf\w*\b|napfd|rapfd"),
    ("Coverage-rate (APxC)", r"\bap[a-z]{1,3}c\b|apcc|apbc|apsc|apdc|aptc|\bapc\b|aprc"),
    ("Prediction quality (P/R/F1, accuracy)", r"precision|recall|f-?measure|f1|accuracy|\bauc\b|rmse|\bmap\b|sensitivity|top-n|\bfm\b"),
    ("Safety / inclusiveness", r"inclusive|safety|\bfdeloss|reduction in fault detection"),
    ("Fault detection (counts, rates, loss)", r"\\brf\\b|\\bffr\\b|rftc|first fail|fault|bug|failure|defect|mutation score|mutant|kill|hmfd|\bttf\b|\bfdl\b|\bfdr\b|race|reveal|detect"),
    ("Suite size / reduction", r"reduction|reduced|size|selected|\brs\b|\brr\b|\bssr|\btsr|\bntr\b|number of (selected )?test|percentage of (selected )?tests|% test|tests? needed|required tests|representation"),
    ("Coverage", r"coverage|\bscr\b|\bbcl\b|\bmdl\b"),
    ("Time / cost", r"time|cost|effort|duration|runtime|overhead|speed|iterations|feedback|saved|cycle"),
]


def metric_parts(value):
    out = []
    for p in split_top(value, ",;"):
        p = re.sub(r"\([^)]*\)", "", p).strip()
        if p and p.lower() not in ("not reported", "none"):
            out.append(p)
    return out


def metric_categories(value):
    cats = []
    for p in metric_parts(value):
        low = p.lower()
        for cat, pat in METRIC_RULES:
            if re.search(pat, low):
                cats.append(cat)
                break
        else:
            cats.append("Other")
    return list(dict.fromkeys(cats))


METRIC_ORDER = ["APFD and variants", "APFDc (cost-cognizant)", "Coverage-rate (APxC)", "Fault detection (counts, rates, loss)",
                "Safety / inclusiveness", "Suite size / reduction", "Coverage", "Time / cost",
                "Prediction quality (P/R/F1, accuracy)", "MO quality indicator", "Other"]

# ---------------------------------------------------------------- SUTs
SUT_RULES = [
    ("Public industrial dataset", r"paint ?control|iof ?/ ?rol|iofrol|\\brol\\b|gsdtsr|google (shared )?(dataset|test)"),
    ("SIR", r"\bSIR\b|siemens (c )?programs|siemens suite|print_?tokens|\btcas\b|schedule2|totinfo"),
    ("Defects4J", r"defects4j"),
    ("Apache Projects", r"apache"),
    ("Industrial / Proprietary", r"industr|proprietar|compan|ericsson|\bABB\b|cisco|google|microsoft|westermo|huawei|alibaba|\bIBM\b|samsung|automotive|volvo|\bsaab\b|bosch|telecom|bank|omicron|siemens (?!c )(?!programs)"),
    ("Toy / illustrative example", r"toy|illustrative|hypothetical|worked example|example only|theoretical|synthetic|literature example|handcrafted|hand-crafted|student|running example|small example|motivating example"),
]
SUT_ORDER = ["SIR", "Defects4J", "Apache Projects", "Industrial / Proprietary", "Public industrial dataset", "Other Public Repository",
             "Toy / illustrative example", "Not reported"]
LOC_RE = re.compile(r"(?P<num>\d[\d,]*(?:\.\d+)?)\s*(?P<suf>[kKmM])?\s*(?P<unit>KSLOC|KLOC|MLOC|SLOC|LOC|NCLOC|lines of code)\b", re.I)
# Boehm (1981), COCOMO nominal project sizes in KDSI, used as class upper bounds
SIZE_CLASSES = [("Small ($\\leq$2 KLOC)", 2e3), ("Intermediate (2--8 KLOC)", 8e3), ("Medium (8--32 KLOC)", 32e3),
                ("Large (32--128 KLOC)", 128e3), ("Very large (128--512 KLOC)", 512e3), ("Beyond very large ($>$512 KLOC)", math.inf)]


def sut_categories(value):
    s = value
    if re.match(r"\s*(none|not reported)\b", s, re.I) and not re.search(r"\(.*(SIR|defects4j)", s, re.I):
        return ["Not reported"]
    cats = []
    pub = SUT_RULES[0][1]
    if re.search(pub, s, re.I):
        cats.append("Public industrial dataset")
    # mentions of public industrial datasets (and their description up to the next ';') must not count as proprietary
    s_wo_pub = re.sub(r"(" + pub + r")[^;]*", " ", s, flags=re.I)
    cats += [c for c, pat in SUT_RULES[1:] if re.search(pat, s_wo_pub, re.I)]
    rest = s
    for _, pat in SUT_RULES:
        rest = re.sub(pat, "", rest, flags=re.I)
    named_other = re.search(r"github|open[- ]source|\bjava\b|\bc\+\+|\bpython|android|web app|\bjs\b|javascript|program|project|dataset|benchmark", rest, re.I)
    if named_other and not any(c in cats for c in ("SIR", "Defects4J", "Apache Projects")) or (named_other and re.search(r"github|open[- ]source", rest, re.I)):
        cats.append("Other Public Repository")
    if not cats:
        cats.append("Other Public Repository")
    return list(dict.fromkeys(cats))


def max_loc(value):
    best = None
    for m in LOC_RE.finditer(value):
        num = float(m.group("num").replace(",", ""))
        suf = (m.group("suf") or "").lower()
        unit = m.group("unit").upper()
        if suf == "k" or unit.startswith("K"):
            num *= 1e3
        if suf == "m" or unit.startswith("M"):
            num *= 1e6
        best = num if best is None else max(best, num)
    return best


def size_class(loc):
    for name, ub in SIZE_CLASSES:
        if loc <= ub:
            return name
    return SIZE_CLASSES[-1][0]


# ---------------------------------------------------------------- helpers
def streams_of(r):
    return [s for s in STREAMS if s in r["optimization_class"]]


def tax_list(r):
    out = []
    for t in r["taxonomy_class"]:
        out += [x.strip() for x in t.split(" + ") if x.strip()]
    return out


def objective_label(r):
    v = r["objectives"].strip().lower()
    for k in ("single", "multi", "many"):
        if v.startswith(k):
            return k
    return "none"


def year_int(r):
    return int(re.search(r"\d{4}", str(r["year"])).group())


# ---------------------------------------------------------------- funnel (from the repository files)
def funnel():
    bib = parse_bib(QA_BIB)

    def rows(p):
        ws = openpyxl.load_workbook(p, data_only=True).active
        return [(norm(ws.cell(r, 1).value), norm(ws.cell(r, 2).value), ws.cell(r, 19).value, ws.cell(r, 1).value)
                for r in range(2, ws.max_row + 1)]

    QA, PO = rows(QA_XLSX), rows(POST_XLSX)
    DE = set((a, b) for a, b, _, _ in rows(DE_XLSX))
    j, inpost = 0, [None] * len(QA)
    for i, (t, a, _, _) in enumerate(QA):
        if j < len(PO) and PO[j][0] == t and PO[j][1] == a:
            inpost[i] = j
            j += 1
    dele = {}
    for line in TO_DELETE.read_text(encoding="utf-8").splitlines():
        if line.strip():
            t, _, n = line.partition("->")
            dele[norm(t)] = n.strip()
    recs = []
    for i, e in enumerate(bib):
        t, a, _, raw = QA[i]
        p = inpost[i]
        y = re.search(r"\d{4}", e.get("year") or "")
        recs.append(dict(i=i, t=t, y=int(y.group()) if y else None, cls=e.get("classification"), post=p is not None,
                         fdq=PO[p][2] if p is not None else None, final=(t, a) in DE, note=(dele.get(t) or "").upper(),
                         chinese=bool(re.search(r"[一-鿿]", raw or ""))))
    groups = collections.defaultdict(list)
    for r in recs:
        groups[r["t"]].append(r)
    canon = {t: ([r for r in g if r["final"]] or g)[0]["i"] for t, g in groups.items()}
    out = collections.Counter()
    by = collections.defaultdict(list)
    for r in recs:
        n = r["note"]
        if r["y"] is not None and r["y"] < 2013:
            k = "pre2013"
        elif "ACCESS" in n:
            k = "nofulltext"
        elif "ENGLISH" in n or r["chinese"]:
            k = "nonenglish"
        elif canon[r["t"]] != r["i"]:
            k = "duplicate"
        elif not r["post"]:
            k = "otherfulltext"
        elif r["fdq"] is not None and r["fdq"] < 0.5 - 1e-9:
            k = "lowfdq"
        elif r["final"]:
            k = "final"
        else:
            k = "unexplained"
        out[k] += 1
        by[k].append(r)
    out["total"] = len(recs)
    out["lowfdq_ps"] = sum(1 for r in by["lowfdq"] if r["cls"] == "PS")
    out["lowfdq_sec"] = out["lowfdq"] - out["lowfdq_ps"]
    out["corpus_ps"] = sum(1 for r in recs if r["cls"] == "PS")
    out["corpus_slr"] = sum(1 for r in recs if r["cls"] == "SLR")
    out["corpus_rw"] = sum(1 for r in recs if r["cls"] == "RW")
    return dict(out)


# ---------------------------------------------------------------- outputs
AV = REPO / "Analysis_and_Visualization"


def write_csv(path, header, rows):
    import csv
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


# ---------------------------------------------------------------- bibliography of analysed studies
DROP_FIELDS = {"abstract", "keywords", "keyword", "note", "classification", "idq", "cdq", "fdq", "cdq_a", "cdq_b",
               "publication_stage", "issn", "isbn", "url", "location", "address", "issue_date", "articleno", "numpages", "series"}


def clean_entry(raw, key, extra_author=None):
    head = re.match(r"@(\w+)\s*\{", raw)
    etype = head.group(1).lower() if head else "article"
    fields = {}
    for m in re.finditer(r"^\s*(\w+)\s*=\s*", raw, re.M):
        name, i = m.group(1).lower(), m.end()
        if name in DROP_FIELDS or name.startswith("cdq_"):
            continue
        if i < len(raw) and raw[i] == "{":
            d, j = 0, i
            while j < len(raw):
                if raw[j] == "{":
                    d += 1
                elif raw[j] == "}":
                    d -= 1
                    if d == 0:
                        break
                j += 1
            val = raw[i + 1:j]
        else:
            mm = re.match(r'"([^"]*)"|([^,\n]*)', raw[i:])
            val = (mm.group(1) or mm.group(2) or "").strip()
        val = re.sub(r"(?<!\\)([&%#])", r"\\\1", val)  # escape LaTeX specials (e.g. "Software & Systems Modeling")
        fields.setdefault(name, val.strip())
    if not fields.get("author") and extra_author:  # snowballing records often lack authors (missing_authors.json)
        fields = {"author": extra_author, **fields}
    if etype not in ("article", "inproceedings", "incollection", "book"):
        etype = "inproceedings" if "booktitle" in fields else "article"
    if "page" in fields and "pages" not in fields:
        fields["pages"] = fields.pop("page")
    body = ",\n".join(f"  {k} = {{{v}}}" for k, v in fields.items() if v)
    return f"@{etype}{{{key},\n{body}\n}}\n"


def build_slr_bib(final_titles_in_order, old_bib_path, out_path):
    old_txt = old_bib_path.read_text(encoding="utf-8")
    old_keys = re.findall(r"^@\w+\{([^,]+),", old_txt, re.M)
    old_entries = parse_bib(old_bib_path)
    old_raw = re.split(r"\n(?=@)", old_txt)
    old_raw = [e for e in old_raw if e.lstrip().startswith("@")]
    old_by_title = {norm(e.get("title")): (k, raw) for k, e, raw in zip(old_keys, old_entries, old_raw)}
    qa_txt = QA_BIB.read_text(encoding="utf-8")
    qa_raw = [e for e in re.split(r"\n(?=@)", qa_txt) if e.lstrip().startswith("@")]
    qa_entries = parse_bib(QA_BIB)
    qa_by_title = {}
    for e, raw in zip(qa_entries, qa_raw):
        qa_by_title.setdefault(norm(e.get("title")), raw)
    next_id = max(int(k.split("_")[1]) for k in old_keys if re.match(r"paper_\d+$", k)) + 1
    keymap, chunks, reused = {}, [], 0
    for t in final_titles_in_order:
        if t in BIB_CANONICAL:
            k = old_by_title[t][0] if t in old_by_title else f"paper_{next_id}"
            if t in old_by_title:
                reused += 1
            else:
                next_id += 1
            chunks.append(canonical_entry(t, k))
            keymap[t] = k
            continue
        if t in old_by_title:
            k, raw = old_by_title[t]
            chunks.append(raw.strip() + "\n")
            reused += 1
        else:
            k = f"paper_{next_id}"
            next_id += 1
            raw = qa_by_title.get(t)
            if raw is None:  # title variant (e.g. "12.4 - ...")
                raw = next(v for kk, v in qa_by_title.items() if t in kk or kk in t)
            fix = MISSING_AUTHORS.get(t, {}).get("author")
            chunks.append(clean_entry(raw, k, fix))
        keymap[t] = k
    out_path.write_text("\n".join(chunks), encoding="utf-8")
    return keymap, reused


# ---------------------------------------------------------------- main
def main():
    paper = Path(sys.argv[1]).expanduser().resolve()
    figdir, gendir = paper / "_figures2", paper / "_generated2"
    datadir, tabdir = AV / "data", AV / "tables"
    for d in (figdir, gendir, datadir, tabdir, AV / "figures"):
        d.mkdir(parents=True, exist_ok=True)

    R = json.loads(EXTRACTION.read_text(encoding="utf-8"))
    ws = openpyxl.load_workbook(DE_XLSX).active
    final_rows = [(norm(ws.cell(r, 1).value), ws.cell(r, 4).value, ws.cell(r, 3).value) for r in range(2, ws.max_row + 1)]
    post = openpyxl.load_workbook(POST_XLSX, data_only=True).active
    idq = {norm(post.cell(r, 1).value): post.cell(r, 3).value for r in range(2, post.max_row + 1)}

    keymap, reused = build_slr_bib([t for t, _, _ in final_rows], paper / "slr.bib", paper / "slr2.bib")
    key = lambda r: keymap[norm(r["title"])]  # noqa: E731
    S = {"n_final": len(final_rows), "n_ps": len(R), "bib_reused_keys": reused}
    S["n_slr"] = sum(1 for _, c, _ in final_rows if c == "SLR")
    S["n_rw"] = sum(1 for _, c, _ in final_rows if c == "RW")
    S["funnel"] = funnel()
    cite = lambda rs: "\\citeslr{" + ",".join(sorted({key(r) for r in rs}, key=lambda k: int(k.split("_")[1]))) + "}" if rs else "--"  # noqa: E731

    # ---- IDQ by type
    idq_tab = collections.Counter((c, idq.get(t)) for t, c, _ in final_rows)
    S["idq"] = {f"{c}|{v}": n for (c, v), n in idq_tab.items()}
    levels = sorted({v for (_, v) in idq_tab if v is not None})
    write_csv(datadir / "idq_by_type.csv", ["idq", "PS", "SLR", "RW"],
              [[l] + [idq_tab.get((c, l), 0) for c in ("PS", "SLR", "RW")] for l in levels])

    # ---- trends
    years = sorted({year_int(r) for r in R})
    S["year_min"], S["year_max"] = years[0], years[-1]
    by_year = collections.Counter(year_int(r) for r in R)
    by_year_stream = collections.Counter((year_int(r), s) for r in R for s in streams_of(r))
    S["by_year"] = dict(by_year)
    S["stream_tot"] = {s: sum(1 for r in R if s in streams_of(r)) for s in STREAMS}
    S["stream_only"] = {s: sum(1 for r in R if streams_of(r) == [s]) for s in STREAMS}
    S["multi_stream"] = sum(1 for r in R if len(streams_of(r)) > 1)
    S["out_of_scope"] = sum(1 for r in R if not streams_of(r))
    hits = collections.Counter()
    for e in parse_bib(REPO / "2_Duplicate_Removal" / "CitationsNoDuplicates.bib"):
        m = re.search(r"\d{4}", e.get("year") or "")
        if m:
            hits[int(m.group())] += 1
    S["search_hits_by_year"] = {y: hits.get(y, 0) for y in years}
    write_csv(datadir / "trend_by_year.csv",
              ["year", "minimization", "selection", "prioritization", "included_primary_studies", "records_retrieved"],
              [[y] + [by_year_stream.get((y, s), 0) for s in STREAMS] + [by_year[y], hits.get(y, 0)] for y in years])
    # citation question of the appraisal by publication year (age effect)
    post_ws = openpyxl.load_workbook(POST_XLSX, data_only=True).active
    q1 = collections.defaultdict(list)
    yr_of = {norm(e.get("title")): e.get("year") for e in parse_bib(QA_BIB)}
    for rr in range(2, post_ws.max_row + 1):
        t = norm(post_ws.cell(rr, 1).value)
        y = re.search(r"\d{4}", str(yr_of.get(t) or ""))
        vals = [post_ws.cell(rr, c).value for c in (4, 5)]
        vals = [v for v in vals if isinstance(v, (int, float))]
        if y and vals:
            q1[int(y.group())].append(sum(vals) / len(vals))
    S["citation_q1_by_year"] = {y: round(sum(v) / len(v), 2) for y, v in sorted(q1.items()) if y >= 2013}

    # ---- reproducibility
    def rep(r):
        v = r["reproducibility"]
        return None if isinstance(v, str) else float(v)

    method_ps = [r for r in R if rep(r) is not None]
    S["rep_n"] = len(method_ps)
    S["rep"] = {str(k): sum(1 for r in method_ps if rep(r) == k) for k in (0.0, 0.5, 1.0)}
    S["rep_by_stream"] = {s: {str(k): sum(1 for r in method_ps if s in streams_of(r) and rep(r) == k) for k in (0.0, 0.5, 1.0)} for s in STREAMS}
    periods = [(2013, 2016), (2017, 2020), (2021, 2026)]
    S["rep_by_period"] = {f"{a}-{b}": {str(k): sum(1 for r in method_ps if a <= year_int(r) <= b and rep(r) == k) for k in (0.0, 0.5, 1.0)} for a, b in periods}
    write_csv(datadir / "reproducibility_by_year.csv", ["year", "studies_with_method", "full_1", "partial_0.5", "none_0"],
              [[y, sum(1 for r in method_ps if year_int(r) == y)] +
               [sum(1 for r in method_ps if year_int(r) == y and rep(r) == k) for k in (1.0, 0.5, 0.0)] for y in years])

    # ---- industrial collaboration
    col = [r for r in R if r.get("industrial_collaboration") in (0, 1)]
    S["collab_n"] = len(col)
    S["collab_yes"] = sum(1 for r in col if r["industrial_collaboration"] == 1)
    S["collab_by_stream"] = {s: sum(1 for r in col if s in streams_of(r) and r["industrial_collaboration"] == 1) for s in STREAMS}
    S["collab_by_period"] = {f"{a}-{b}": [sum(1 for r in col if a <= year_int(r) <= b and r["industrial_collaboration"] == 1), sum(1 for r in col if a <= year_int(r) <= b)] for a, b in periods}

    # ---- taxonomy / algorithm / metric per stream
    S["tax"] = {}
    tables = []
    for s in STREAMS:
        ps = [r for r in R if s in streams_of(r)]
        meth = [r for r in ps if tax_list(r) != ["no proposed method"]]
        tax_count = collections.Counter(t for r in meth for t in tax_list(r))
        used_new = [c for c in NEW_CLASSES if tax_count.get(c)]
        shared = [c for c in tax_count if c not in ORIGINAL[s] and c not in NEW_CLASSES]
        rows = ORIGINAL[s] + sorted(shared, key=lambda c: -tax_count[c]) + used_new
        need_new = [r for r in meth if any(t in NEW_CLASSES for t in tax_list(r))]
        only_new = [r for r in meth if all(t in NEW_CLASSES for t in tax_list(r))]
        own_section = [r for r in meth if any(t in ORIGINAL[s] for t in tax_list(r))]
        imperfect = [r for r in meth if re.search(r"imperfect|loose|weak fit|rough|poor fit|fits no|no existing class|nearest|only partially", r.get("notes", ""), re.I)]
        S["tax"][s] = dict(papers=len(ps), with_method=len(meth), counts=dict(tax_count), imperfect=len(imperfect),
                           unused_original=[c for c in ORIGINAL[s] if not tax_count.get(c)],
                           shared=shared, new=used_new, need_new=len(need_new), only_new=len(only_new),
                           own_section=len(own_section))
        A = collections.Counter()
        M = collections.Counter()
        fam_tot = collections.Counter()
        met_tot = collections.Counter()
        for r in meth:
            fams = families(r["algorithm_family"])
            mets = metric_categories(r["evaluation metric"])
            fam_tot.update(set(fams))
            met_tot.update(set(m for m in mets if m != "Statistical test / effect size"))
            for t in tax_list(r):
                for f in fams:
                    A[(t, f)] += 1
                for m in mets:
                    if m != "Statistical test / effect size":
                        M[(t, m)] += 1
        S["tax"][s]["families"] = dict(fam_tot)
        S["tax"][s]["metrics"] = dict(met_tot)
        fcols = [f for f in FAMILY_ORDER if fam_tot.get(f)]
        mcols = [m for m in METRIC_ORDER if met_tot.get(m)]
        for mat, cols, fname in ((A, fcols, f"taxonomy_x_algorithm_{s}.csv"), (M, mcols, f"taxonomy_x_metric_{s}.csv")):
            write_csv(datadir / fname, ["taxonomy_class", "new_class"] + cols,
                      [[t, int(t in NEW_CLASSES)] + [mat.get((t, c), 0) for c in cols] for t in rows])
        # unclassifiable papers table
        for r in need_new:
            tables.append((s, r))
    # new class table (one row per class, studies per stream)
    lines = ["\\begin{tabular}{>{\\raggedright\\arraybackslash}p{3.4cm} c c c >{\\raggedright\\arraybackslash}p{6.2cm}}", "\\toprule",
             "\\textit{New class} & \\textit{TSM} & \\textit{TCS} & \\textit{TCP} & \\textit{Studies} \\\\", "\\midrule"]
    S["new_class_papers"] = {}
    for c in NEW_CLASSES:
        rs = [r for r in R if c in tax_list(r)]
        if not rs:
            continue
        per = [sum(1 for r in rs if s in streams_of(r)) for s in STREAMS]
        S["new_class_papers"][c] = len(rs)
        lines.append(f"{c} & {per[0] or '--'} & {per[1] or '--'} & {per[2] or '--'} & {cite(rs)} \\\\")
    lines += ["\\bottomrule", "\\end{tabular}"]
    (gendir / "table_new_classes.tex").write_text("\n".join(lines), encoding="utf-8")

    # ---- leveraged features of the papers that needed a new class (for the text; not a table)
    S["need_new_examples"] = {c: [{"key": key(r), "features": r["leveraged feature"], "family": r["algorithm_family"]} for r in R if c in tax_list(r)] for c in NEW_CLASSES}

    # ---- algorithm families overall + AI
    fam_all = collections.Counter(f for r in R for f in set(families(r["algorithm_family"])))
    S["families_all"] = dict(fam_all)
    ai_ps = [r for r in R if set(families(r["algorithm_family"])) & AI_FAMILIES]
    learn_ps = [r for r in R if set(families(r["algorithm_family"])) & LEARNING_FAMILIES]
    S["ai_ps"], S["learn_ps"] = len(ai_ps), len(learn_ps)
    models = collections.Counter()
    for r in learn_ps + [r for r in ai_ps if r not in learn_ps]:
        for name, pat in AI_MODEL_PATTERNS:
            if re.search(pat, r["algorithm_family"], re.I):
                models[name] += 1
    S["ai_models"] = dict(models)
    S["llm_ps"] = sum(1 for r in R if "LLM" in families(r["algorithm_family"]))
    S["learn_by_period"] = {f"{a}-{b}": [sum(1 for r in learn_ps if a <= year_int(r) <= b), sum(1 for r in R if a <= year_int(r) <= b)] for a, b in periods}
    S["learn_by_stream"] = {s: sum(1 for r in learn_ps if s in streams_of(r)) for s in STREAMS}
    S["learn_rep"] = {str(k): sum(1 for r in learn_ps if rep(r) == k) for k in (0.0, 0.5, 1.0)}
    S["learn_industrial_sut"] = sum(1 for r in learn_ps if "Industrial / Proprietary" in sut_categories(r["sut"]))
    S["learn_ci"] = sum(1 for r in learn_ps if re.search(r"continuous integration|\bCI\b|travis|build", r["sut"] + r["leveraged feature"], re.I))

    # ---- objectives / multi-objective focus
    obj = collections.Counter(objective_label(r) for r in R)
    S["objectives"] = dict(obj)
    S["aggregated"] = sum(1 for r in R if objective_label(r) == "single" and re.search(r"aggregat", r["objectives"], re.I))
    S["objectives_by_stream"] = {s: dict(collections.Counter(objective_label(r) for r in R if s in streams_of(r))) for s in STREAMS}
    mo = [r for r in R if objective_label(r) in ("multi", "many")]
    S["mo_n"] = len(mo)
    mo_ind = [r for r in mo if "MO quality indicator" in metric_categories(r["evaluation metric"])]
    S["mo_with_indicator"] = len(mo_ind)
    S["mo_indicator_keys"] = [key(r) for r in mo_ind]
    S["mo_metrics"] = dict(collections.Counter(m for r in mo for m in metric_categories(r["evaluation metric"])))
    S["mo_stat"] = sum(1 for r in mo if "Statistical test / effect size" in metric_categories(r["evaluation metric"]))
    S["mo_compare_single"] = None  # filled by hand if needed
    algo = collections.Counter()
    for r in mo:
        a = r["algorithm_family"]
        for name, pat in [("NSGA-II/III", r"nsga"), ("MOPSO / multi-objective PSO", r"mopso|multi-objective pso|particle swarm"),
                          ("SPEA2", r"spea"), ("MOEA/D", r"moea/d"), ("Other evolutionary / swarm", r"genetic|\bga\b|ant colony|aco|harmony|bat|bee|cuckoo|evolution")]:
            if re.search(pat, a, re.I):
                algo[name] += 1
                break
        else:
            algo["Non-evolutionary (greedy, ILP, ...)"] += 1
    S["mo_algorithms"] = dict(algo)
    combos = collections.Counter()
    for r in mo:
        o = r["objectives"].lower()
        tags = []
        for tag, pat in [("fault detection", r"fault|failure|defect|mutant|apfd"), ("cost / time", r"cost|time|durat|effort|budget"),
                         ("coverage", r"coverage|cover"), ("requirements / business value", r"requirement|value|priority|customer|risk"),
                         ("history", r"histor"), ("diversity", r"divers|similar|distance")]:
            if re.search(pat, o):
                tags.append(tag)
        combos[" + ".join(tags) or "other"] += 1
    S["mo_combos"] = dict(combos.most_common())
    labs = [m for m in METRIC_ORDER + ["Statistical test / effect size"] if S["mo_metrics"].get(m)]
    write_csv(datadir / "mo_metrics.csv", ["metric_category", "studies", "multi_objective_studies"],
              [[m, S["mo_metrics"][m], len(mo)] for m in labs])

    # ---- metric categories overall
    S["metrics_all"] = dict(collections.Counter(m for r in R for m in metric_categories(r["evaluation metric"])))
    S["apfd_only"] = sum(1 for r in R if [m for m in metric_categories(r["evaluation metric"]) if m != "Statistical test / effect size"] == ["APFD and variants"])
    S["stat_tests"] = sum(1 for r in R if "Statistical test / effect size" in metric_categories(r["evaluation metric"]))

    # ---- SUTs
    sut_stream = {s: collections.Counter() for s in STREAMS}
    for r in R:
        cats = sut_categories(r["sut"])
        for s in streams_of(r):
            sut_stream[s].update(cats)
    S["sut_stream"] = {s: dict(c) for s, c in sut_stream.items()}
    S["sut_all"] = dict(collections.Counter(c for r in R for c in sut_categories(r["sut"])))
    write_csv(datadir / "sut_provenance.csv", ["problem", "source", "studies"],
              [[s, c, sut_stream[s][c]] for s in STREAMS for c in SUT_ORDER if sut_stream[s].get(c)])
    locs = {r["pdf_number"]: max_loc(r["sut"]) for r in R}
    with_loc = [r for r in R if locs[r["pdf_number"]]]
    S["loc_reported"] = len(with_loc)
    sc = collections.Counter(size_class(locs[r["pdf_number"]]) for r in with_loc)
    S["size_classes"] = {n: sc.get(n, 0) for n, _ in SIZE_CLASSES}
    S["industrial_only"] = sum(1 for r in R if sut_categories(r["sut"]) == ["Industrial / Proprietary"])
    S["industrial_any"] = S["sut_all"].get("Industrial / Proprietary", 0)
    S["toy_only"] = sum(1 for r in R if sut_categories(r["sut"]) == ["Toy / illustrative example"])
    S["toy_any"] = S["sut_all"].get("Toy / illustrative example", 0)
    write_csv(datadir / "sut_size_classes.csv", ["size_class", "upper_bound_loc", "studies"],
              [[n.replace("$\\leq$", "<=").replace("$>$", ">").replace("--", "-"), "" if ub == math.inf else int(ub), S["size_classes"][n]]
               for n, ub in SIZE_CLASSES])

    # ---- methodology flow (numbers from the repository; database counts from 1_Citations/Info.rtf)
    fu = S["funnel"]
    db = {"IEEE Xplore": 251, "ACM DL": 77, "ScienceDirect": 305, "Scopus": 670}
    S["db"] = db
    n_dedup = len(parse_bib(REPO / "2_Duplicate_Removal" / "CitationsNoDuplicates.bib"))
    n_inc = len(parse_bib(REPO / "3_Inclusion_Exclusion_Criteria" / "AfterInclusionCriteria.bib"))
    n_exc = len(parse_bib(REPO / "3_Inclusion_Exclusion_Criteria" / "AfterExclusionCriteria.bib"))
    n_snow_raw = len(parse_bib(REPO / "5_Snowballing" / "NewSnowballedPapers.bib"))
    n_snow = len(parse_bib(REPO / "5_Snowballing" / "SnowballedPapersNoDuplicates.bib"))
    n_snow_in = len(parse_bib(REPO / "5_Snowballing" / "SnowballedAfterExclusion.bib"))
    S.update(n_dedup=n_dedup, n_inc=n_inc, n_exc=n_exc, n_snow_raw=n_snow_raw, n_snow=n_snow, n_snow_in=n_snow_in)
    steps = [
        ("1. Search", f"IEEE Xplore {db['IEEE Xplore']}, ACM DL {db['ACM DL']},\nScienceDirect {db['ScienceDirect']}, Scopus {db['Scopus']}\n2013 -- June 2026", f"{sum(db.values())} records"),
        ("2. Duplicate removal", f"-{sum(db.values()) - n_dedup} duplicates", f"{n_dedup} studies"),
        ("3. Inclusion / exclusion", f"INC on title/abstract: {n_inc}\nEXC-1..EXC-4", f"{n_exc} studies"),
        ("4. Classification", "PS / SR / SLR", f"{n_exc} studies"),
        ("5. Snowballing", f"backward + forward (OpenAlex)\n{n_snow} unique candidates", f"+{n_snow_in} -> {fu['total']} studies"),
        ("6. Full-text check", f"pre-2013 {fu.get('pre2013', 0)}, no full text {fu.get('nofulltext', 0)},\nnon-English {fu.get('nonenglish', 0)}, duplicates {fu.get('duplicate', 0)}, other {fu.get('otherfulltext', 0)}", f"{fu['total'] - fu.get('pre2013', 0) - fu.get('nofulltext', 0) - fu.get('nonenglish', 0) - fu.get('duplicate', 0) - fu.get('otherfulltext', 0)} studies"),
        ("7. Quality appraisal", f"FDQ = mean(IDQ, CDQ) >= 0.5\n-{fu.get('lowfdq', 0)} studies", f"{S['n_final']} studies ({S['n_ps']} PS)"),
        ("8. Data extraction\n& synthesis", "extraction form, close coding", "RQ1, RQ2"),
    ]
    write_csv(datadir / "methodology_steps.csv", ["step", "details", "output"], [list(st) for st in steps])

    # ---- numbers.tex
    fu = S["funnel"]
    nums = {
        "nFinal": S["n_final"], "nPS": S["n_ps"], "nSLR": S["n_slr"], "nRW": S["n_rw"], "nSec": S["n_slr"] + S["n_rw"],
        "nCorpus": fu["total"], "nPreTwentyThirteen": fu.get("pre2013", 0), "nNoFullText": fu.get("nofulltext", 0),
        "nNonEnglish": fu.get("nonenglish", 0), "nDuplicates": fu.get("duplicate", 0), "nOtherFullText": fu.get("otherfulltext", 0),
        "nLowFDQ": fu.get("lowfdq", 0), "nLowFDQps": fu["lowfdq_ps"], "nLowFDQsec": fu["lowfdq_sec"],
        "yearMin": S["year_min"], "yearMax": S["year_max"],
        "nTSM": S["stream_tot"]["minimization"], "nTCS": S["stream_tot"]["selection"], "nTCP": S["stream_tot"]["prioritization"],
        "nMultiStream": S["multi_stream"], "nOutOfScope": S["out_of_scope"],
        "nRepMethods": S["rep_n"], "nRepZero": S["rep"]["0.0"], "nRepHalf": S["rep"]["0.5"], "nRepOne": S["rep"]["1.0"],
        "nNoMethod": S["n_ps"] - S["rep_n"],
        "nCollab": S["collab_yes"], "nCollabN": S["collab_n"],
        "nAI": S["ai_ps"], "nLearning": S["learn_ps"], "nLLM": S["llm_ps"],
        "nMO": S["mo_n"], "nMOind": S["mo_with_indicator"], "nAggregated": S["aggregated"],
        "nMulti": obj.get("multi", 0), "nMany": obj.get("many", 0), "nSingle": obj.get("single", 0),
        "nLOC": S["loc_reported"], "nIndustrialAny": S["industrial_any"], "nIndustrialOnly": S["industrial_only"],
        "nDBtotal": sum(db.values()), "nDedup": n_dedup, "nAfterINC": n_inc, "nAfterEXC": n_exc,
        "nSnowRaw": n_snow_raw, "nSnow": n_snow, "nSnowIn": n_snow_in, "nIEEE": db["IEEE Xplore"], "nACM": db["ACM DL"],
        "nSD": db["ScienceDirect"], "nScopus": db["Scopus"], "nDBdup": sum(db.values()) - n_dedup,
        "nPublicIndustrial": S["sut_all"].get("Public industrial dataset", 0),
        "nToyAny": S["toy_any"], "nToyOnly": S["toy_only"], "nAPFDonly": S["apfd_only"], "nStatTests": S["stat_tests"],
    }
    for s, tag in (("minimization", "TSM"), ("selection", "TCS"), ("prioritization", "TCP")):
        t = S["tax"][s]
        nums[f"n{tag}method"] = t["with_method"]
        nums[f"n{tag}neednew"] = t["need_new"]
        nums[f"n{tag}onlynew"] = t["only_new"]
        nums[f"n{tag}ownsection"] = t["own_section"]
    pct = lambda a, b: f"{100 * a / b:.1f}" if b else "0"  # noqa: E731
    nums.update({"pRepZero": pct(S["rep"]["0.0"], S["rep_n"]), "pRepHalf": pct(S["rep"]["0.5"], S["rep_n"]),
                 "pRepOne": pct(S["rep"]["1.0"], S["rep_n"]), "pCollab": pct(S["collab_yes"], S["collab_n"]),
                 "pMOind": pct(S["mo_with_indicator"], S["mo_n"]), "pLOC": pct(S["loc_reported"], S["n_ps"])})

    def macro_name(k):  # LaTeX macro names cannot contain digits
        return k

    (gendir / "numbers.tex").write_text(
        "% generated by 8_Data_Synthesis/synthesize.py -- do not edit by hand\n" +
        "\n".join(f"\\newcommand{{\\{macro_name(k)}}}{{{v}\\xspace}}" for k, v in nums.items()) + "\n", encoding="utf-8")

    # ---- all-studies citation list
    allkeys = sorted({keymap[t] for t, _, _ in final_rows}, key=lambda k: int(k.split("_")[1]))
    (gendir / "all_studies.tex").write_text("\\citeslr{" + ", ".join(allkeys) + "}", encoding="utf-8")

    for f in gendir.glob("*.tex"):  # LaTeX tables and numbers, also kept in the repository
        (tabdir / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
    sys.path.insert(0, str(AV / "scripts"))
    import plot_figures  # noqa: E402
    plot_figures.main(figdir)

    S["keys_by_pdf"] = {r["pdf_number"]: key(r) for r in R}
    (REPO / "8_Data_Synthesis" / "stats.json").write_text(json.dumps(S, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    print(json.dumps({k: v for k, v in S.items() if k not in ("need_new_examples", "keys_by_pdf", "tax")}, indent=1, default=str)[:6000])
    for s in STREAMS:
        print(s, {k: v for k, v in S["tax"][s].items() if k not in ("counts",)})


if __name__ == "__main__":
    main()
