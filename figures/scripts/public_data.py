"""公开样板的显式下载、冻结与离线校验；统计属于各套 prepare.py。"""
from __future__ import annotations
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen
import tempfile
import pandas as pd


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def fetch(root, repo, commit, path, records, *, license, url=None):
    url = url or f"https://raw.githubusercontent.com/{repo}/{commit}/{path}"
    identity = {"repository": repo, "commit": commit, "url": url}
    key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()[:20]
    target = Path(root) / ".cache" / key / Path(path).name
    receipt = target.with_name(target.name + ".source.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        if not receipt.exists():
            raise ValueError(f"缓存缺少来源记录：{target}")
        cached = json.loads(receipt.read_text())
        if cached.get("identity") != identity or cached.get("sha256") != sha(target):
            raise ValueError(f"缓存来源或内容校验失败：{target}")
    else:
        with urlopen(url, timeout=120) as response:
            payload = response.read()
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as stream:
            stream.write(payload)
            temporary = Path(stream.name)
        temporary.replace(target)
        receipt.write_text(json.dumps({"identity": identity, "sha256": sha(target)}, indent=2) + "\n")
    records.append({"url": url, "repository": repo, "commit": commit,
                    "path": path, "sha256": sha(target), "bytes": target.stat().st_size,
                    "license": license})
    return target


def freeze(root, frames, records, metadata):
    root = Path(root)
    data = root / "data"
    data.mkdir(exist_ok=True)
    for name, frame in frames.items():
        frame.to_csv(data / f"{name}.csv", index=False, float_format="%.15g")
    manifest = {"schema": "public-figure-input-v1", "prepared_utc": datetime.now(timezone.utc).isoformat(),
                "sources": records, "analysis": metadata,
                "analysis_code": {"prepare.py": sha(root / "prepare.py"),
                                  "public_data.py": sha(__file__)},
                "tables": {f"{name}.csv": sha(data / f"{name}.csv") for name in frames}}
    (data / "provenance.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")


def load_tables(root, output):
    root, output = Path(root), Path(output)
    path = root / "data/provenance.json"
    if not path.exists():
        raise FileNotFoundError("缺少冻结输入；先显式执行 python run.py --prepare")
    manifest = json.loads(path.read_text())
    current = {"prepare.py": sha(root / "prepare.py"), "public_data.py": sha(__file__)}
    if current != manifest["analysis_code"]:
        raise ValueError("STALE_INPUTS：准备代码已改变；先显式执行 --prepare 重新核验")
    tables, paths = {}, []
    dest = output / "tables"
    dest.mkdir(parents=True, exist_ok=True)
    for name, digest in manifest["tables"].items():
        source = root / "data" / name
        if sha(source) != digest:
            raise ValueError(f"冻结源表校验失败：{name}")
        shutil.copyfile(source, dest / name)
        tables[Path(name).stem] = pd.read_csv(source)
        paths.append(dest / name)
    shutil.copyfile(path, dest / path.name)
    paths.append(dest / path.name)
    return tables, paths, manifest
