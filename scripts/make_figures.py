"""Figures from results/eval.json."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

R = json.loads(Path("results/eval.json").read_text())
BLUE, GREY, AMBER = "#1f5f8b", "#8a94a3", "#c8782a"
names = [
    ("agent", "Agent", R["agent"]),
    *[
        (k, k.replace("single_shot_", "single-shot ").replace("_", " "), v["summary"])
        for k, v in R["baselines"].items()
    ],
]
fig, (a, b) = plt.subplots(1, 2, figsize=(12.5, 5.2), gridspec_kw={"width_ratios": [1, 1.25]})
x = np.arange(len(names))
a.bar(x - 0.2, [n[2]["fact_recall"] * 100 for n in names], 0.38, color=[BLUE] + [GREY] * 3, label="Fact recall")
a.bar(
    x + 0.2,
    [n[2]["hallucination_rate"] * 100 for n in names],
    0.38,
    color=[AMBER] * 4,
    label="Wrong or unsupported share of returned facts",
)
for i, n in enumerate(names):
    a.text(i - 0.2, n[2]["fact_recall"] * 100 + 1.5, f"{n[2]['fact_recall']:.0%}", ha="center", fontsize=9)
    a.text(
        i + 0.2, n[2]["hallucination_rate"] * 100 + 1.5, f"{n[2]['hallucination_rate']:.0%}", ha="center", fontsize=9
    )
short = ["Agent", "Single-shot\nchrono, 120k", "Single-shot\nreverse, 120k", "Single-shot\nchrono, no limit"]
a.set_xticks(x, short, fontsize=8.5)
a.set_ylim(0, 112)
a.set_ylabel("%")
a.legend(frameon=False, fontsize=8.5, loc="upper right")
a.spines[["top", "right"]].set_visible(False)
a.set_title("20 tasks, 51 hand-labelled facts", loc="left", fontsize=11)
ids = [t["id"] for t in R["per_task"]]
grid = np.array(
    [[t["matched"] / t["n_labelled"] for t in R["per_task"]]]
    + [[p["matched"] / p["n_labelled"] for p in v["per_task"]] for v in R["baselines"].values()]
)
im = b.imshow(grid, cmap="Blues", vmin=0, vmax=1, aspect="auto")
b.set_yticks(range(4), [s_.replace("\n", " ") for s_ in short], fontsize=8.5)
b.set_xticks(range(len(ids)), [i[1:] for i in ids], fontsize=8)
b.set_xlabel("task")
b.set_title("Share of labelled facts recovered, per task", loc="left", fontsize=11)
for i in range(grid.shape[0]):
    for j in range(grid.shape[1]):
        b.text(
            j,
            i,
            f"{grid[i, j]:.0%}" if grid[i, j] not in (0, 1) else ("✓" if grid[i, j] == 1 else "·"),
            ha="center",
            va="center",
            fontsize=7,
            color="white" if grid[i, j] > 0.6 else "#333",
        )
fig.tight_layout()
Path("figures").mkdir(exist_ok=True)
fig.savefig("figures/eval.png", dpi=160)
print("saved figures/eval.png")
