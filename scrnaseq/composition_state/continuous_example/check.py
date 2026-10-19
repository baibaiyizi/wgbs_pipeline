#!/usr/bin/env python3
"""宿主冻结检查器：真实媒体、冻结表、生产源码及参考 PNG 一致性。"""
import hashlib
import json
from pathlib import Path
import sys
from PIL import Image
import fitz

def sha(path):
    with Path(path).open("rb") as stream:return hashlib.file_digest(stream,"sha256").hexdigest()

def check(candidate,frozen):
    example=frozen/"scrnaseq/composition_state/continuous_example"
    expected=json.loads((example/"expected.json").read_text())
    for name,digest in expected["table_sha256"].items():
        assert sha(example/"tables"/name)==digest,f"frozen input modified: {name}"
        assert sha(candidate/"tables"/name)==digest,f"candidate table changed: {name}"
    plots=candidate/"plots/composition_state"
    rec=json.loads((plots/"figure.json").read_text())
    assert rec["receipt_schema"]=="figure-set-v1" and rec["status"]=="COMPLETED"
    assert rec["statistics_recomputed"] is False and rec["parameters"]["actual_panel_count"]==4
    assert rec["parameters"]["composition_method"]=="source_data_shared_canvas"
    assert rec["parameters"]["input_media_files"]==[]
    assert rec["geometry"]["minimum_visible_font_pt"]>=7
    assert not rec["geometry"]["small_text"] and not rec["geometry"]["text_outside_canvas"]
    assert rec["producer"]["sha256"]==sha(frozen/"figures/scripts/composition_state.py")
    assert sha(plots/"figure.png")==expected["reference_png_sha256"],"rendered scientific geometry differs from frozen public example"
    for name in ["figure.png","figure.pdf"]:assert sha(plots/name)==rec["outputs"][name]
    with Image.open(plots/"figure.png") as im:
        assert im.mode=="RGB" and im.width>2000 and im.height>2000
        im.verify()
    with fitz.open(plots/"figure.pdf") as doc:
        assert len(doc)==1
        page=doc[0]; assert abs(page.rect.width*25.4/72-183)<.1 and abs(page.rect.height*25.4/72-183)<.1
        spans=[s for block in page.get_text("dict")["blocks"] if "lines" in block for line in block["lines"] for s in line["spans"] if s["text"].strip()]
        assert min(s["size"] for s in spans)>=6.99
        text=page.get_text()
        assert all(v in text for v in ["A\n","B\n","C\n","D\n","ISG15","Control","Stimulated"])
        fonts=page.get_fonts(full=True)
        assert fonts and all(doc.extract_font(f[0])[3] for f in fonts)
    assert "statistics_recomputed: false" in (candidate/"report.md").read_text()
    return {"passed":True,"reason":"four-panel public-data redraw matches frozen tables, producer and reference geometry; real PDF/PNG inspected","valid_negative":False,"metrics":{"scientific_panels":4,"n_donors":8,"statistics_recomputed":False}}

if __name__=="__main__":
    try:result=check(Path(sys.argv[1]),Path(sys.argv[2]))
    except Exception as exc:result={"passed":False,"reason":f"{type(exc).__name__}: {exc}","valid_negative":False,"metrics":{}}
    print(json.dumps(result));sys.exit(0 if result["passed"] else 1)
