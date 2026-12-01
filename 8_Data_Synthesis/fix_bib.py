#!/usr/bin/env python3
"""
Rebuild clean BibTeX metadata for the analysed studies (and the extra secondary studies cited in the
Related Work) from Crossref, and store it in bib_canonical.json (keyed by normalised title).
synthesize.py uses bib_canonical.json when it writes slr2.bib, so the fix survives regeneration.

Title and year are kept from our data (they are what the analysis uses); authors, venue, entry type,
volume, number, pages, publisher and DOI come from Crossref.

Usage: python3 fix_bib.py <paper_dir>
"""
import html
import unicodedata
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0] / "7_Data_Extraction"))
from create_data_extraction_xlsx import parse_bib, norm  # noqa: E402

QA_BIB = HERE.parents[0] / "6_Quality_Appraisal" / "QualityAppraisal_WithIDQ.bib"
CACHE = HERE / "crossref_cache.json"
OUT = HERE / "bib_canonical.json"
MANUAL = HERE / "bib_manual.json"   # entries without a usable Crossref record, filled by hand

H = {"User-Agent": "slr-bib-fixer/1.0"}


def get(url):
    req = urllib.request.Request(url, headers=H)
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.load(r)["message"]


def tex(s):
    s = html.unescape(re.sub(r"<[^>]+>", "", s or ""))
    s = unicodedata.normalize("NFC", s).replace("i\u0307", "i").replace("\u0307", "")
    s = s.replace("‐", "-").replace("‑", "-").replace("–", "--").replace("—", "---").replace(" ", " ")
    s = re.sub(r"(?<!\\)([&%#_])", r"\\\1", s)
    return re.sub(r"\s+", " ", s).strip()


def person(a):
    fam, giv = a.get("family", "").strip(), a.get("given", "").strip()
    if not fam:
        return None
    # organisations listed as authors (Crossref quirk)
    if re.search(r"college|university|department|institute|school|faculty", fam + " " + giv, re.I):
        return None
    fam, giv = fam.replace("\u0130", "I"), giv.replace("\u0130", "I")  # Turkish dotted capital I
    if fam.isupper() and len(fam) > 3:
        fam = fam.title()
    if giv.isupper() and len(giv) > 3:
        giv = giv.title()
    return tex(f"{fam}, {giv}" if giv else fam)


def from_crossref(m, title, year):
    typ = m.get("type", "")
    authors = [p for p in (person(a) for a in m.get("author", [])) if p]
    venue = tex((m.get("container-title") or [""])[0])
    f = {"author": " and ".join(authors), "title": title, "year": str(year)}
    if typ == "journal-article":
        et = "article"
        f["journal"] = venue
        for src, dst in (("volume", "volume"), ("issue", "number")):
            if m.get(src):
                f[dst] = tex(m[src])
    elif typ in ("proceedings-article", "book-chapter", "posted-content", "other", "book"):
        et = "inproceedings"
        f["booktitle"] = venue
        if m.get("publisher"):
            f["publisher"] = tex(m["publisher"])
    else:
        et = "article"
        f["journal"] = venue
    if m.get("page"):
        f["pages"] = tex(m["page"]).replace("--", "-").replace("-", "--")
    elif m.get("article-number"):
        f["articleno"] = tex(m["article-number"])
    f["doi"] = m.get("DOI", "").lower()
    return et, f


def main():
    paper = Path(sys.argv[1]).expanduser()
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    manual = json.loads(MANUAL.read_text()) if MANUAL.exists() else {}
    qa_doi = {}
    for e in parse_bib(QA_BIB):
        if e.get("doi"):
            qa_doi.setdefault(norm(e.get("title")), e["doi"].strip())
    targets = []
    for bibfile in ("slr2.bib", "bibliography2.bib"):
        txt = (paper / bibfile).read_text(encoding="utf-8")
        for chunk in re.split(r"\n(?=@)", txt):
            m = re.match(r"\s*@\w+\{([^,]+),", chunk)
            if not m:
                continue
            key = m.group(1)
            if bibfile == "bibliography2.bib" and not key.startswith("paper_"):
                continue
            e = parse_bib_entry(chunk)
            targets.append((key, e))
    out, report = {}, []
    for key, e in targets:
        title, year = e.get("title", "").strip(), re.search(r"\d{4}", e.get("year", "")).group()
        t = norm(title)
        if t in manual:
            out[t] = manual[t]
            report.append((key, "manual", ""))
            continue
        doi = (e.get("doi") or qa_doi.get(t) or "").strip().lower()
        doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", doi)
        rec = None
        try:
            if doi:
                rec = cache.get(doi) or get("https://api.crossref.org/works/" + urllib.parse.quote(doi))
                cache[doi] = rec
            if rec is None or norm((rec.get("title") or [""])[0]) not in (t,) and not (t in norm((rec.get("title") or [""])[0]) or norm((rec.get("title") or [""])[0]) in t):
                q = cache.get("q:" + t) or get("https://api.crossref.org/works?rows=5&query.bibliographic=" + urllib.parse.quote(title))
                cache["q:" + t] = q
                rec = next((x for x in q.get("items", []) if norm((x.get("title") or [""])[0]) == t), None)
        except Exception as ex:  # noqa: BLE001
            report.append((key, "error", str(ex)))
            continue
        time.sleep(0.2)
        if rec is None:
            report.append((key, "unresolved", title[:70]))
            continue
        et, f = from_crossref(rec, tex(title), year)
        if not f["author"]:
            report.append((key, "no authors in crossref", title[:70]))
            old = e.get("author", "")
            if old:
                f["author"] = old
        out[t] = {"type": et, "fields": f}
        report.append((key, "crossref", ""))
    CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    for r in report:
        if r[1] != "crossref":
            print(*r)
    print("canonical entries:", len(out), "of", len(targets))


def parse_bib_entry(chunk):
    fields = {}
    for m in re.finditer(r"^\s*(\w+)\s*=\s*", chunk, re.M):
        name, i = m.group(1).lower(), m.end()
        if i < len(chunk) and chunk[i] == "{":
            d, j = 0, i
            while j < len(chunk):
                if chunk[j] == "{":
                    d += 1
                elif chunk[j] == "}":
                    d -= 1
                    if d == 0:
                        break
                j += 1
            fields.setdefault(name, chunk[i + 1:j])
    return fields


if __name__ == "__main__":
    main()
