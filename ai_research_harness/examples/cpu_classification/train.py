"""Small CPU baseline and candidate; FROZEN_DIR points to immutable inputs."""
import csv
import json
import os
from pathlib import Path

import numpy as np
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, balanced_accuracy_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

# One candidate change per managed attempt. The host freezes evaluation.
C = 1.0
frozen = Path(os.environ['FROZEN_DIR'])

def read(name):
    values = np.genfromtxt(frozen / 'data' / f'{name}.csv', delimiter=',', skip_header=1)
    return values[:, 1:-1], values[:, -1].astype(int), values[:, 0].astype(int)

X_train, y_train, _ = read('train')
X_val, y_val, _ = read('validation')
X_test, _, ids = read('test')
baseline = DummyClassifier(strategy='most_frequent').fit(X_train, y_train)
model = make_pipeline(StandardScaler(), LogisticRegression(C=C, random_state=19, max_iter=2000)).fit(X_train, y_train)
output = Path('result')
output.mkdir(exist_ok=True)
with (output / 'predictions.csv').open('w') as handle:
    writer = csv.writer(handle)
    writer.writerow(['sample_id', 'baseline', 'candidate'])
    writer.writerows(zip(ids, baseline.predict(X_test), model.predict(X_test)))
metrics = {'C': C, 'n_train': len(y_train), 'n_validation': len(y_val), 'n_test': len(ids),
           'baseline_validation_accuracy': accuracy_score(y_val, baseline.predict(X_val)),
           'candidate_validation_accuracy': accuracy_score(y_val, model.predict(X_val)),
           'candidate_validation_balanced_accuracy': balanced_accuracy_score(y_val, model.predict(X_val))}
(output / 'metrics.json').write_text(json.dumps(metrics, indent=2) + '\n')
(output / 'report.md').write_text('# CPU 分类演示\n\n'
    '固定 Wine 样本划分；先在训练集拟合缩放器和模型，再评价验证集。\n'
    f'训练/验证/测试样本数：{len(y_train)}/{len(y_val)}/{len(ids)}。\n'
    f'基线验证准确率：{metrics["baseline_validation_accuracy"]:.6f}；'
    f'候选验证准确率：{metrics["candidate_validation_accuracy"]:.6f}。\n'
    '测试集预测由冻结验收器独立计分。此小数据演示不代表外部泛化或研究创新。\n')
