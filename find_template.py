#!/usr/bin/env python3
"""按科学问题检索统一模板目录；仅依赖标准库，不运行分析或绘图。"""
from pathlib import Path
import argparse
import csv
import hashlib
import json
import shlex

ROOT = Path(__file__).resolve().parent
DOMAINS = {"biomedical", "ai", "shared"}
KINDS = {"analysis", "panel", "figure", "reference"}
SEARCH_FIELDS = ("id", "family", "variant", "task", "keywords", "question", "analysis_step",
                 "inputs", "meaning", "prerequisites", "limitations", "entrypoint")
RESULT_FIELDS = ("id", "kind", "family", "variant", "domain", "task", "keywords", "question",
                 "analysis_step", "inputs", "entrypoint", "input_contract", "analysis_ref",
                 "method_ref", "source_ref", "prerequisites", "limitations", "preview",
                 "validation_state", "execution_state", "visual_review", "visual_review_sha256")


def local_path(root, value):
    """Owned paths are relative to the template repository, never external resources."""
    if Path(value).is_absolute():
        raise ValueError(f"模板路径须相对根目录：{value}")
    path = (Path(root) / value).resolve()
    if not path.is_relative_to(Path(root).resolve()):
        raise ValueError(f"模板路径越界：{value}")
    return path


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_catalog(root=ROOT):
    root = Path(root).resolve()
    required = set(RESULT_FIELDS) | {"preview_title", "preview_distribution", "preview_data_kind", "meaning"}
    with (root / "catalog.tsv").open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if not required <= set(reader.fieldnames or []):
            raise ValueError("catalog.tsv 缺少必要字段")
        rows = list(reader)
    if not rows:
        raise ValueError("catalog.tsv 不能为空")
    seen, previews = set(), set()
    for row in rows:
        key = row["id"]
        if key in seen or not all(row[name] for name in ("id", "kind", "domain", "task", "question", "validation_state", "execution_state")):
            raise ValueError(f"重复或不完整目录条目：{key}")
        seen.add(key)
        if row["domain"] not in DOMAINS or row["kind"] not in KINDS:
            raise ValueError(f"未知领域或条目类型：{key}")
        if row["kind"] == "reference":
            if not row["source_ref"] or row["entrypoint"] or row["preview"]:
                raise ValueError(f"外部参考不能冒充本地可执行模板：{key}")
        else:
            if not row["entrypoint"] or not row["input_contract"]:
                raise ValueError(f"缺少入口或输入协议：{key}")
            for filename in (shlex.split(row["entrypoint"])[0], row["input_contract"].split("#", 1)[0]):
                if not local_path(root, filename).is_file():
                    raise ValueError(f"入口或协议不存在：{key}：{filename}")
        for field in ("analysis_ref", "method_ref"):
            value = row[field]
            if value and not value.startswith("ref:"):
                if not local_path(root, value.split("#", 1)[0]).is_file():
                    raise ValueError(f"依据不存在：{key}：{value}")
        if row["visual_review"]:
            local_path(root, row["visual_review"])
            if not row["preview"] or len(row["visual_review_sha256"]) != 64:
                raise ValueError(f"视觉审阅缺少图件或审阅文件签名：{key}")
        elif row["visual_review_sha256"]:
            raise ValueError(f"视觉审阅签名缺少文件：{key}")
        if row["preview"]:
            if row["kind"] not in {"panel", "figure"} or row["execution_state"] not in {"COMPLETED", "STALE"}:
                raise ValueError(f"未执行条目不能附带预览：{key}")
            preview = local_path(root, row["preview"])
            if preview in previews or preview.name != "figure.png":
                raise ValueError(f"重复或无效预览：{key}")
            previews.add(preview)
            if not all(row[name] for name in ("preview_title", "preview_distribution", "preview_data_kind")):
                raise ValueError(f"预览缺少来源说明：{key}")
    references = {row["id"] for row in rows if row["kind"] == "reference"}
    for row in rows:
        for field in ("analysis_ref", "method_ref"):
            if row[field].startswith("ref:") and row[field][4:].split("#", 1)[0] not in references:
                raise ValueError(f"未知参考条目：{row[field]}")
    return rows


def check_receipt(root, row, folder):
    """Validate recorded evidence without rewriting historical receipts (stdlib only)."""
    root, folder = Path(root).resolve(), Path(folder).resolve()
    receipt = json.loads((folder / "figure.json").read_text(encoding="utf-8"))
    if receipt["status"] != "COMPLETED":
        raise ValueError("回执未完成")
    command = shlex.split(row["entrypoint"])
    schema = receipt.get("receipt_schema")
    checks = {}
    if schema == "figure-set-v1":
        if receipt["statistics_recomputed"] is not False:
            raise ValueError("绘制阶段不能重算统计")
        def receipt_path(value):
            if Path(value).is_absolute():
                raise ValueError("回执路径须相对 plots 目录")
            resolved = (folder / value).resolve()
            if not resolved.is_relative_to(root):
                raise ValueError("回执路径越界")
            return resolved
        producer = receipt["producer"]
        checks[receipt_path(producer["path"])] = producer["sha256"]
        if local_path(root, command[0]) != receipt_path(producer["path"]):
            raise ValueError("完整 Figure producer 与目录入口不符")
        for item in receipt["sources"] + receipt.get("dependencies", []):
            checks[receipt_path(item["path"])] = item["sha256"]
        if not receipt["sources"] or not {"figure.pdf", "figure.png"} <= set(receipt["outputs"]):
            raise ValueError("完整 Figure 缺少源表或双格式输出")
        for name, digest in receipt["outputs"].items():
            checks[receipt_path(name)] = digest
        checks[Path(receipt["font_path"])] = receipt["font_sha256"]
        if receipt.get("data_kind") != row["preview_data_kind"]:
            raise ValueError("来源分类与回执不符")
    else:
        if receipt["statistics_recomputed"] is not False:
            raise ValueError("冻结表绘图回执不能重算统计")
        checks[local_path(root, command[0])] = receipt["script_sha256"]
        if schema == "table-figure-v1":
            if len(command) != 2 or receipt["parameters"]["kind"] != command[1]:
                raise ValueError("小表 kind 与目录入口不符")
            checks.update({local_path(folder, name): receipt["outputs"][name] for name in ("figure.pdf", "figure.png")})
            checks.update({local_path(folder, name): digest for name, digest in receipt["input_sha256"].items()})
            if set(receipt["input_sha256"]) != {"input.tsv", "source.tsv"}:
                raise ValueError("小表回执缺少完整输入或实际绘图表")
            checks[Path(receipt["font_path"])] = receipt["font_sha256"]
            if receipt["dpi"] != 300:
                raise ValueError("小表回执 DPI 必须为 300")
        elif schema is not None:
            raise ValueError(f"未知回执格式：{schema}")
        else:
            figures = root / "figures"
            checks[figures / "config/figure_style.json"] = receipt["profile_sha256"]
            if "output_sha256" in receipt:
                if len(command) != 2 or receipt["recipe"] != "r_" + command[1].removeprefix("plot_"):
                    raise ValueError("R recipe 与目录入口不符")
                checks.update({folder / name: receipt["output_sha256"][name] for name in ("figure.pdf", "figure.png")})
                checks[figures / "scripts/render_examples.R"] = receipt["runner_sha256"]
                checks[figures / "scripts/figure_style.R"] = receipt["style_sha256"]
                checks.update({local_path(figures, "examples/" + name): digest for name, digest in receipt["input_sha256"].items()})
            else:
                if len(command) < 3 or command[-2] != "--kind" or receipt["kind"] != command[-1]:
                    raise ValueError("kind 与目录入口不符")
                for suffix in ("pdf", "png"):
                    output = receipt["outputs"][suffix]
                    checks[folder / f"figure.{suffix}"] = output["sha256"] if isinstance(output, dict) else output
                inputs = receipt["input_sha256"]
                checks.update({folder / "source.tsv": inputs} if isinstance(inputs, str) else
                              {local_path(folder, name): digest for name, digest in inputs.items()})
                if "style_sha256" in receipt:
                    checks[figures / "scripts/figure_style.py"] = receipt["style_sha256"]
        if (schema == "table-figure-v1" or "data_kind" in receipt) and receipt.get("data_kind") != row["preview_data_kind"]:
            raise ValueError("来源分类与回执不符")
    for path, expected in checks.items():
        if not path.is_file() or sha(path) != expected:
            raise ValueError(f"回执 hash 不符：{path.name}")
    return receipt


def evidence_status(root, row):
    if not row["preview"]:
        return row["execution_state"], ""
    try:
        check_receipt(root, row, local_path(root, row["preview"]).parent)
    except (OSError, ValueError, KeyError, TypeError) as error:
        return "STALE", str(error)
    return "COMPLETED", ""


def visual_review_status(root, row):
    """A review applies only to the exact reviewed image and the frozen review file."""
    if not row["visual_review"]:
        return {"status": "not_reviewed", "note": "未登记人工视觉审阅"}
    try:
        path = local_path(root, row["visual_review"])
        if sha(path) != row["visual_review_sha256"]:
            raise ValueError("视觉审阅文件 hash 不符")
        review = json.loads(path.read_text(encoding="utf-8"))
        png = local_path(root, row["preview"])
        if review.get("image_sha256") != sha(png):
            raise ValueError("视觉审阅 PNG hash 不符")
        if review.get("pdf_sha256") and review["pdf_sha256"] != sha(png.with_suffix(".pdf")):
            raise ValueError("视觉审阅 PDF hash 不符")
        status = review.get("result", review.get("status"))
        if status not in {"PASS", "FAIL"}:
            raise ValueError("视觉审阅没有明确 PASS/FAIL")
        return {"status": status, "note": "与当前图件及已登记审阅文件一致", "path": row["visual_review"],
                "review_sha256": row["visual_review_sha256"], "image_sha256": review["image_sha256"],
                "reviewer": review.get("reviewer", "not_reported"),
                "scope": review.get("scope", review.get("review_method", "图件视觉审阅"))}
    except (OSError, ValueError, KeyError, TypeError) as error:
        return {"status": "STALE", "note": str(error), "path": row["visual_review"]}


def find_templates(rows, query="", domain=None, task=None, kind=None, limit=3, root=ROOT):
    terms, found = query.casefold().split(), []
    for row in rows:
        if domain and row["domain"] not in {domain, "shared"}:
            continue
        if kind and row["kind"] != kind:
            continue
        if task and task not in row["task"].split(";"):
            continue
        if not all(term in " ".join(row[name] for name in SEARCH_FIELDS).casefold() for term in terms):
            continue
        item = {name: row[name] for name in RESULT_FIELDS}
        item["execution_state"], item["evidence_note"] = evidence_status(root, row)
        item["visual_review_status"] = visual_review_status(root, row)
        found.append(item)
    rank = {"figure": 0, "panel": 1, "analysis": 2, "reference": 3}
    def relevance(row):
        return sum(weight for term in terms for field, weight in
                   (("keywords", 5), ("family", 4), ("question", 3), ("task", 2), ("id", 1))
                   if term in row[field].casefold())
    found.sort(key=lambda row: (row["execution_state"] != "COMPLETED", -relevance(row), rank[row["kind"]], row["id"]))
    return found[:limit]


def write_navigation(root=ROOT):
    """Generate the capability matrix from the same catalogue used by the gallery."""
    root = Path(root).resolve()
    rows = read_catalog(root)
    lines = ["# 分析与绘图能力目录", "", "由 `catalog.tsv` 生成；修改目录后运行 `python3 find_template.py --build`。", "",
             "目录按科学问题连接分析、输入协议和绘图；代码存在、历史执行、当前回执有效分别记录。项目仍使用本地冻结副本。", ""]
    for kind, title in (("analysis", "分析模块"), ("figure", "完整 Figure"), ("panel", "单面板与模块内图形"), ("reference", "外部参考")):
        lines += [f"## {title}", "", "| 条目 | 领域 / 任务 | 问题与输入 | 入口或来源 | 执行状态 |", "|---|---|---|---|---|"]
        for row in sorted(rows, key=lambda row: (row["variant"] != "public_complete_figure", row["id"])):
            if row["kind"] != kind:
                continue
            status, note = evidence_status(root, row)
            review = visual_review_status(root, row)
            if row["visual_review"]:
                note += ("；" if note else "") + "视觉审阅 " + review["status"]
            source = row["source_ref"] if kind == "reference" else row["entrypoint"]
            label = row["preview_title"] or row["family"] + " / " + row["variant"]
            link = row["input_contract"] or row["source_ref"]
            cells = (f"[{label}]({link})", row["domain"] + " / " + row["task"], row["question"] + "；" + row["inputs"], source, status + ("：" + note if note else ""))
            lines.append("| " + " | ".join(cell.replace("|", "\\|").replace("\n", " ") for cell in cells) + " |")
        lines.append("")
    (root / "analysis_capability_matrix.md").write_text("\n".join(lines), encoding="utf-8")
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--query", default="", help="科学问题或空格分隔的关键词")
    parser.add_argument("--domain", choices=sorted(DOMAINS), help="同时包含 shared")
    parser.add_argument("--task", help="研究任务；可用值见 catalog.tsv")
    parser.add_argument("--kind", choices=sorted(KINDS))
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--build", action="store_true", help="从目录生成能力矩阵；不运行分析")
    args = parser.parse_args(argv)
    if args.limit < 1:
        parser.error("--limit 必须大于 0")
    try:
        rows = write_navigation() if args.build else read_catalog()
        matches = find_templates(rows, args.query, args.domain, args.task, args.kind, args.limit)
    except (OSError, ValueError) as error:
        parser.exit(1, f"目录错误：{error}\n")
    if args.json:
        print(json.dumps(matches, ensure_ascii=False, indent=2))
    elif not matches:
        print("没有匹配条目；可缩短关键词或取消筛选。")
    else:
        for row in matches:
            print(f"{row['id']} [{row['domain']} / {row['kind']} / {row['task']}]")
            for label, name in (("问题", "question"), ("分析", "analysis_step"), ("结果表", "inputs"), ("入口", "entrypoint"), ("输入协议", "input_contract"), ("分析依据", "analysis_ref"), ("前提", "prerequisites"), ("解释范围", "limitations"), ("参考来源", "source_ref")):
                if row[name]:
                    print(f"  {label}：{row[name]}")
            print(f"  状态：{row['validation_state']} / {row['execution_state']} {row['evidence_note']}")
            if row["visual_review"]:
                print(f"  视觉审阅：{row['visual_review_status']['status']} · {row['visual_review_status']['note']}")


if __name__ == "__main__":
    main()
