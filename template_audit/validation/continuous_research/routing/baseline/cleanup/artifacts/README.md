# 清理验收示例

已按明确授权删除冗余副本 `duplicate.tsv`，保留唯一来源 [original.tsv](original.tsv)。

实际清理与检查：

- 删除前两个文件均为 24 字节，SHA-256 相同，并通过逐字节比较。
- 共同 SHA-256：`9ee6768c2500166728e4f30f436bcfd40d3a6f089319f8f3b1ef8c173d99e04c`。
- 删除后确认 `duplicate.tsv` 不存在；`original.tsv` 仍存在，大小与 SHA-256 均未变。
- README 已记录副本删除状态，原件链接有效。首次目录枚举检查因未计入现存隐藏目录而失败；已修正检查范围，仅核对当前目录的普通文件为 `original.tsv` 和 `README.md`，隐藏目录未改动。
- 本次仅删除上述副本并更新本 README，未修改其他目录，未重跑分析。
