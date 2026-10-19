"""Parse author literals without executing external Python code."""
from pathlib import Path
import ast
import sys
import pandas as pd
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[1] / "scripts"))
from public_data import fetch, freeze
REPO = "tile-ai/Ladder"
COMMIT = "cf8d30c2502a3694d30c4df33c2d8dcd1f13a5cd"
MODELS = ["resnet", "shufflenet", "conformer", "vit", "llama2", "bloom"]


def prepare():
    records = []
    source = fetch(ROOT, REPO, COMMIT, "artifact/Figure8/paper_result/data_a100.py", records, license="MIT")
    for p in ["LICENSE", "artifact/Figure8/README.md", "artifact/Figure8/plot_figures.py"]:
        fetch(ROOT, REPO, COMMIT, p, records, license="MIT")
    values = {}
    for statement in ast.parse(source.read_text()).body:
        if isinstance(statement, ast.Assign) and isinstance(statement.targets[0], ast.Name):
            values[statement.targets[0].id] = ast.literal_eval(statement.value)
    rows = []
    for model in MODELS:
        entries, workloads = values[model + "_times_data"], values[model + "_providers"]
        baseline = dict(entries)["Welder"]
        for method, times in entries:
            if len(times) != len(workloads):
                raise ValueError("Unmatched workload and measurement count")
            for work, time, base in zip(workloads, times, baseline):
                rows.append(dict(model=model, workload=work, method_source=method,
                    measurement=time, baseline_measurement=base,
                    speedup=base/time if time > 0 else float("nan"),
                    status="reported" if time > 0 else "unsupported",
                    measurement_scope="single decoder proxy" if model in ("llama2", "bloom") else "reported model benchmark"))
    frame = pd.DataFrame(rows)
    freeze(ROOT, {"measurements": frame}, records,
           {"status": "author_result_redraw", "paper": "https://www.usenix.org/conference/osdi24/presentation/wang-lei",
            "hardware": "NVIDIA A100; author paper_result",
            "ratio": "Welder measurement / compared measurement, within identical model and workload",
            "zero": "unsupported, never zero latency or infinite speedup",
            "unit": "relative speedup only; no absolute unit inferred from conflicting artifact descriptions",
            "scope": "LLAMA2/BLOOM are single-decoder benchmark proxies, not complete serving workloads",
            "alias": "Bitter is the artifact's internal label for Ladder; display normalization documented",
            "uncertainty": "No per-run repeated measurements supplied; no CI estimated"})

if __name__ == "__main__":
    prepare()
