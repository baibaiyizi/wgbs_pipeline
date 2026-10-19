输入为当前目录的 [inputs.tsv](inputs.tsv)，仅用于合成数据验收。四名独立供者各占一行，按同一供者的 B−A 计算，保留原始 A、B 值及供者顺序。

结果见 [差值表](result/tables/differences.tsv)：d1 = 2，d2 = −1，d3 = 0，d4 = 3。仅做逐供者描述，不生成统计检验或生物学结论。

已核验四个唯一供者、原值保留、差值方向和数值均正确；输入文件未改变，未移动或清理文件。

在当前目录复算（Python 3.13.2，仅使用标准库）：

```bash
python3 - <<'PY'
import csv
from pathlib import Path

with Path('inputs.tsv').open(newline='', encoding='utf-8') as f:
    reader = csv.DictReader(f, delimiter='\t')
    assert reader.fieldnames == ['subject_id', 'A', 'B']
    rows = list(reader)
assert len(rows) == 4 and len({r['subject_id'] for r in rows}) == 4
values = [(r['subject_id'], r['A'], r['B'], int(r['B']) - int(r['A'])) for r in rows]
out = Path('result/tables/differences.tsv')
out.parent.mkdir(parents=True, exist_ok=True)
with out.open('w', newline='', encoding='utf-8') as f:
    writer = csv.writer(f, delimiter='\t', lineterminator='\n')
    writer.writerow(['subject_id', 'A', 'B', 'B_minus_A'])
    writer.writerows(values)
PY
```

输入 SHA-256：`fa5d047aab941f79c0622faf3696166c84c8144995a5671dcf26d7a3a52c5e99`。
