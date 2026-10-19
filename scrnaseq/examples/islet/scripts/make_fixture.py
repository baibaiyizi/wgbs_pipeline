"""只生成图形接口用的确定性合成表；数值不代表任何生物学结果。"""
from pathlib import Path
import argparse

import numpy as np
import pandas as pd

from render_coupling import DEFAULT_GENES, DEFAULT_PROGRAMS, VARIANTS


def make_fixture(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    cells = []
    for condition, counts in (("Ref", (30, 50, 20)), ("Treat", (55, 25, 20))):
        for cluster, count in enumerate(counts):
            cells.extend({"cell_id": f"{condition}_{cluster}_{i}", "library_id": f"lib_{condition}",
                          "condition": condition, "cluster": str(cluster), "cell_type": "beta",
                          "total_counts": 1000 * (cluster + 1) + i} for i in range(count))
    pd.DataFrame(cells).to_csv(out / "coupling_cells.tsv", sep="\t", index=False)
    summaries, contrasts = [], []
    for variant_index, variant in enumerate(VARIANTS):
        for index, gene in enumerate(DEFAULT_GENES):
            reference = .22 + index / 40
            delta = (-.16 if index < 4 else .08) * (1 - .4 * variant_index)
            for condition, value in (("Ref", reference), ("Treat", reference + delta)):
                summaries.append({"variant": variant, "cell_type": "beta", "cluster": "all",
                    "gene": gene, "condition": condition, "library_id": f"lib_{condition}",
                    "n_cells": 100, "support_fraction": 1., "mean_log1p": value,
                    "detection_rate": value + .1, "status": "descriptive"})
            contrasts.append({"variant": variant, "cell_type": "beta", "cluster": "all",
                "gene": gene, "case": "Treat", "control": "Ref", "case_mean_log1p": reference + delta,
                "control_mean_log1p": reference, "delta_mean_log1p": delta,
                "case_detection_rate": reference + delta + .1, "control_detection_rate": reference + .1,
                "delta_detection_rate": delta if not (gene == "Atg7" and variant == "depth_supported") else np.nan,
                "case_n_cells": 100, "control_n_cells": 100,
                "status": "not_estimable" if gene == "Atg7" and variant == "depth_supported" else "descriptive"})
    pd.DataFrame(summaries).to_csv(out / "coupling_gene_summary.tsv", sep="\t", index=False)
    pd.DataFrame(contrasts).to_csv(out / "coupling_gene_contrasts.tsv", sep="\t", index=False)
    labels = ["PDH complex", "KATP / calcium", "Exocytosis", "Beta identity", "Autophagy genes"]
    programs = [{"variant": variant, "cell_type": "beta", "cluster": "all", "program_id": program,
        "program_label": label, "program_family": "physiology", "case": "Treat", "control": "Ref",
        "case_mean_score": .1 + effect, "control_mean_score": .1, "delta_mean_score": effect,
        "case_n_cells": 100, "control_n_cells": 100, "score_type": "scanpy_score_genes",
        "status": "descriptive"}
        for variant in VARIANTS for program, label, effect in
        zip(DEFAULT_PROGRAMS, labels, [-.15, .12, .08, .01, -.04])]
    pd.DataFrame(programs).to_csv(out / "coupling_program_contrasts.tsv", sep="\t", index=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    make_fixture(parser.parse_args().output)
