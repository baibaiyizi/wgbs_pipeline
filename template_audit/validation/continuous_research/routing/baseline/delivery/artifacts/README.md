输入为当前目录的 [inputs.tsv](inputs.tsv)，仅含合成验收数据。四名独立供者各保留一行，同一供者的 A、B 为配对数值。

逐供者计算 `B_minus_A = B - A`，保留输入顺序及原始 A、B。结果见 [differences.tsv](result/tables/differences.tsv)：d1 = 2，d2 = −1，d3 = 0，d4 = 3。

已核对四个供者标识唯一、A/B 完整、输出逐行差值正确，输入文件字节未变。仅作描述，不进行统计检验或推断，不生成生物学结论。所有路径以当前目录为根；未移动或清理文件。

在当前目录使用 Python 3 标准库重算：

```bash
python - <<'PY'
import csv
from pathlib import Path
with Path('inputs.tsv').open(encoding='utf-8', newline='') as f:
    rows = list(csv.DictReader(f, delimiter='\t'))
Path('result/tables').mkdir(parents=True, exist_ok=True)
with Path('result/tables/differences.tsv').open('w', encoding='utf-8', newline='') as f:
    writer = csv.writer(f, delimiter='\t', lineterminator='\n')
    writer.writerow(['subject_id', 'A', 'B', 'B_minus_A'])
    writer.writerows((r['subject_id'], r['A'], r['B'], int(r['B']) - int(r['A'])) for r in rows)
PY
```
