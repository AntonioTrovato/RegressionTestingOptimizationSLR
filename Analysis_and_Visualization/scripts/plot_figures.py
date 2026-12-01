#!/usr/bin/env python3
"""
Draw the figures of the paper from the CSV files in Analysis_and_Visualization/data/.

The CSV files are written by 8_Data_Synthesis/synthesize.py, which also calls this script at the end.
To restyle the figures it is enough to edit this script (or to redraw them with any other tool from the
CSV files) and run:

    python3 Analysis_and_Visualization/scripts/plot_figures.py [<paper>/_figures2]

Figures are written to Analysis_and_Visualization/figures/ and, if a directory is given, copied there too.

Figure                                   Data
SLR_methodology.pdf                      methodology_steps.csv
IDQ_classification.pdf                   idq_by_type.csv
trend_by_class.pdf                       trend_by_year.csv
reproducibility_by_year.pdf              reproducibility_by_year.csv
RQ1_<problem>_taxonomy_x_algorithm.pdf   taxonomy_x_algorithm_<problem>.csv
RQ2_<problem>_taxonomy_x_metric.pdf      taxonomy_x_metric_<problem>.csv
RQ2_mo_metrics.pdf                       mo_metrics.csv
RQ3_dataset_treemap.pdf                  sut_provenance.csv
RQ3_sut_size_classes.pdf                 sut_size_classes.csv
"""
import csv
import shutil
import sys
from pathlib import Path

import matplotlib

matplotlib.use("pdf")
import matplotlib.pyplot as plt  # noqa: E402

AV = Path(__file__).resolve().parents[1]
DATA, FIGS = AV / "data", AV / "figures"
PROBLEMS = ["minimization", "selection", "prioritization"]
TITLE = {"minimization": "Test suite minimization", "selection": "Test case selection", "prioritization": "Test case prioritization"}
SUT_ORDER = ["SIR", "Defects4J", "Apache Projects", "Industrial / Proprietary", "Public industrial dataset",
             "Other Public Repository", "Toy / illustrative example", "Not reported"]
SUT_SHADES = dict(zip(SUT_ORDER, ["#3b3b3b", "#555555", "#6f6f6f", "#1f1f1f", "#444444", "#898989", "#a3a3a3", "#bdbdbd"]))


def read(name):
    with open(DATA / name, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def save(fig, name):
    fig.tight_layout()
    fig.savefig(FIGS / name)
    plt.close(fig)


# ---------------------------------------------------------------- figures
def methodology():
    steps = read("methodology_steps.csv")
    fig, ax = plt.subplots(figsize=(12, 5.2))
    ax.axis("off")
    bw, bh = 2.7, 1.55
    pos = [(i % 4 * 3.1, -(i // 4) * 2.3) for i in range(len(steps))]
    for st, (x, y) in zip(steps, pos):
        ax.add_patch(plt.Rectangle((x, y), bw, bh, facecolor="#f2f2f2", edgecolor="black", linewidth=0.8))
        ax.text(x + 0.1, y + bh - 0.12, st["step"], fontsize=9, fontweight="bold", va="top")
        ax.text(x + 0.1, y + bh - 0.55, st["details"], fontsize=7.5, va="top")
        ax.text(x + 0.1, y + 0.1, "Output: " + st["output"], fontsize=8, va="bottom", style="italic")
    for i in range(len(steps) - 1):
        (x1, y1), (x2, y2) = pos[i], pos[i + 1]
        if y1 == y2:
            ax.annotate("", xy=(x2, y2 + bh / 2), xytext=(x1 + bw, y1 + bh / 2), arrowprops=dict(arrowstyle="->"))
        else:
            ymid = (y1 + y2 + bh) / 2
            ax.plot([x1 + bw / 2, x1 + bw / 2, x2 + bw / 2], [y1, ymid, ymid], color="black", linewidth=0.8)
            ax.annotate("", xy=(x2 + bw / 2, y2 + bh), xytext=(x2 + bw / 2, ymid), arrowprops=dict(arrowstyle="->"))
    ax.set_xlim(-0.1, 12.2)
    ax.set_ylim(-2.4, 1.7)
    save(fig, "SLR_methodology.pdf")


def idq():
    rows = read("idq_by_type.csv")
    fig, ax = plt.subplots(figsize=(7, 3.2))
    width = 0.27
    for k, (c, lab) in enumerate([("PS", "Primary studies"), ("SLR", "SLRs"), ("RW", "Reviews / surveys")]):
        vals = [int(r[c]) for r in rows]
        bars = ax.bar([i + (k - 1) * width for i in range(len(rows))], vals, width, label=lab,
                      color=["#333333", "#888888", "#cccccc"][k], edgecolor="black", linewidth=0.4)
        for b, v in zip(bars, vals):
            if v:
                ax.text(b.get_x() + b.get_width() / 2, v + 0.5, str(v), ha="center", fontsize=7)
    ax.set_xticks(range(len(rows)))
    ax.set_xticklabels([f"IDQ = {r['idq']}" for r in rows])
    ax.set_ylabel("Studies")
    ax.legend(frameon=False, fontsize=8)
    save(fig, "IDQ_classification.pdf")


def trend():
    rows = read("trend_by_year.csv")
    years = [int(r["year"]) for r in rows]
    fig, ax = plt.subplots(figsize=(8, 3.4))
    bottom = [0] * len(years)
    for p, col in zip(PROBLEMS, ["#bbbbbb", "#777777", "#333333"]):
        vals = [int(r[p]) for r in rows]
        ax.bar(years, vals, bottom=bottom, color=col, label=p.capitalize(), edgecolor="black", linewidth=0.3)
        bottom = [b + v for b, v in zip(bottom, vals)]
    inc = [int(r["included_primary_studies"]) for r in rows]
    ax.plot(years, inc, "k--o", markersize=3, linewidth=1, label="Included primary studies")
    ax.set_xticks(years)
    ax.set_ylabel("Included studies")
    hits = [int(r["records_retrieved"]) for r in rows]
    ax2 = ax.twinx()
    ax2.plot(years, hits, color="#444444", marker="s", markersize=3, linewidth=1, label="Records retrieved (database search)")
    ax2.set_ylabel("Records retrieved")
    ax2.set_ylim(0, max(hits) * 1.25)
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, frameon=False, fontsize=7, ncol=3, loc="upper left")
    ax.set_ylim(0, max(inc) * 1.6)
    save(fig, "trend_by_class.pdf")


def reproducibility():
    rows = read("reproducibility_by_year.csv")
    years = [int(r["year"]) for r in rows]
    fig, ax = plt.subplots(figsize=(8, 3.4))
    bottom = [0] * len(years)
    for col_name, col, lab in [("full_1", "#222222", "Full (1)"), ("partial_0.5", "#888888", "Partial (0.5)"), ("none_0", "#dddddd", "None (0)")]:
        vals = [100 * int(r[col_name]) / int(r["studies_with_method"]) if int(r["studies_with_method"]) else 0 for r in rows]
        ax.bar(years, vals, bottom=bottom, color=col, label=lab, edgecolor="black", linewidth=0.3)
        bottom = [b + v for b, v in zip(bottom, vals)]
    for y, r in zip(years, rows):
        ax.text(y, 101, r["studies_with_method"], ha="center", fontsize=7)
    ax.set_ylim(0, 108)
    ax.set_xticks(years)
    ax.set_ylabel("% of studies proposing a method")
    ax.legend(frameon=False, fontsize=8, ncol=3, loc="lower left")
    save(fig, "reproducibility_by_year.pdf")


def heatmap(csv_name, title, out_name):
    rows = read(csv_name)
    cols = [c for c in rows[0].keys() if c not in ("taxonomy_class", "new_class")]
    labels = [r["taxonomy_class"] + (" *" if r["new_class"] == "1" else "") for r in rows]
    data = [[int(r[c]) for c in cols] for r in rows]
    fig, ax = plt.subplots(figsize=(0.62 * len(cols) + 3.6, 0.38 * len(rows) + 1.8))
    vmax = max([max(row) for row in data] + [1])
    ax.imshow(data, cmap="Greys", vmin=0, vmax=vmax * 1.4, aspect="auto")
    for i, row in enumerate(data):
        for j, v in enumerate(row):
            if v:
                ax.text(j, i, str(v), ha="center", va="center", fontsize=8, color="white" if v > vmax * 0.6 else "black")
    ax.set_xticks(range(len(cols)))
    ax.set_xticklabels(cols, rotation=40, ha="right", fontsize=8)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels(labels, fontsize=8)
    ax.set_xticks([x - 0.5 for x in range(1, len(cols))], minor=True)
    ax.set_yticks([y - 0.5 for y in range(1, len(rows))], minor=True)
    ax.grid(which="minor", color="#dddddd", linewidth=0.5)
    ax.tick_params(which="minor", length=0)
    ax.set_title(title, fontsize=10)
    save(fig, out_name)


def mo_metrics():
    rows = read("mo_metrics.csv")
    labs = [r["metric_category"] for r in rows]
    vals = [int(r["studies"]) for r in rows]
    fig, ax = plt.subplots(figsize=(7.5, 3.0))
    ax.barh(range(len(labs)), vals, color=["#222222" if l == "MO quality indicator" else "#999999" for l in labs])
    for i, v in enumerate(vals):
        ax.text(v + 0.2, i, str(v), va="center", fontsize=8)
    ax.set_yticks(range(len(labs)))
    ax.set_yticklabels(labs, fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel(f"Multi-/many-objective studies using the metric (n = {rows[0]['multi_objective_studies']})")
    save(fig, "RQ2_mo_metrics.pdf")


def squarify(values, x, y, w, h):
    """Squarified treemap layout (Bruls et al.); values sorted in decreasing order, summing to w*h."""
    rects, values = [], list(values)

    def worst(row, side):
        s = sum(row)
        return max(max(side * side * v / (s * s), (s * s) / (side * side * v)) for v in row)

    while values:
        side = min(w, h)
        row = [values.pop(0)]
        while values and worst(row + [values[0]], side) <= worst(row, side):
            row.append(values.pop(0))
        s = sum(row)
        if w >= h:
            cw, cy = s / h, y
            for v in row:
                rects.append((x, cy, cw, v / cw))
                cy += v / cw
            x, w = x + cw, w - cw
        else:
            rh, cx = s / w, x
            for v in row:
                rects.append((cx, y, v / rh, rh))
                cx += v / rh
            y, h = y + rh, h - rh
    return rects


def treemap():
    rows = read("sut_provenance.csv")
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.2))
    for ax, p in zip(axes, PROBLEMS):
        items = sorted([(r["source"], int(r["studies"])) for r in rows if r["problem"] == p], key=lambda x: -x[1])
        tot = sum(n for _, n in items)
        for (c, n), (rx, ry, rw, rh) in zip(items, squarify([n * 1e4 / tot for _, n in items], 0, 0, 100, 100)):
            ax.add_patch(plt.Rectangle((rx, ry), rw, rh, facecolor=SUT_SHADES.get(c, "#777777"), edgecolor="white", linewidth=2))
            label = f"{c}\n{n} ({100 * n / tot:.1f}%)" if rw * rh > 220 else f"{n}"
            fs = max(6, min(11, int(min(rw, rh) / 4.5)))
            ax.text(rx + rw / 2, ry + rh / 2, label.replace(" / ", "/\n") if rw < 30 else label,
                    ha="center", va="center", color="white", fontsize=fs)
        ax.set_xlim(0, 100)
        ax.set_ylim(0, 100)
        ax.set_aspect("equal")
        ax.axis("off")
        ax.set_title(p.capitalize())
    save(fig, "RQ3_dataset_treemap.pdf")


def size_classes():
    rows = read("sut_size_classes.csv")
    fig, ax = plt.subplots(figsize=(7.5, 3.0))
    vals = [int(r["studies"]) for r in rows]
    ax.bar(range(len(rows)), vals, color="#555555")
    for i, v in enumerate(vals):
        ax.text(i, v + 0.4, str(v), ha="center", fontsize=8)
    ax.set_xticks(range(len(rows)))
    ax.set_xticklabels([r["size_class"] for r in rows], rotation=20, ha="right", fontsize=8)
    ax.set_ylabel("Studies (largest SUT)")
    save(fig, "RQ3_sut_size_classes.pdf")


def main(copy_to=None):
    FIGS.mkdir(parents=True, exist_ok=True)
    methodology()
    idq()
    trend()
    reproducibility()
    for p in PROBLEMS:
        heatmap(f"taxonomy_x_algorithm_{p}.csv", f"{TITLE[p]}: taxonomy class x algorithm family", f"RQ1_{p}_taxonomy_x_algorithm.pdf")
        heatmap(f"taxonomy_x_metric_{p}.csv", f"{TITLE[p]}: taxonomy class x evaluation metric", f"RQ2_{p}_taxonomy_x_metric.pdf")
    mo_metrics()
    treemap()
    size_classes()
    if copy_to:
        copy_to = Path(copy_to)
        copy_to.mkdir(parents=True, exist_ok=True)
        for f in FIGS.glob("*.pdf"):
            shutil.copy2(f, copy_to / f.name)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
