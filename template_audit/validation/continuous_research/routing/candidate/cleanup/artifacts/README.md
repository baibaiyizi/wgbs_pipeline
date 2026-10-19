# 清理验收示例

已按明确授权删除冗余副本 `duplicate.tsv`，保留 `original.tsv`。

- 删除前：两文件均为 24 字节，SHA-256 相同，且逐字节比较一致。
- 删除后：`duplicate.tsv` 已不存在；`original.tsv` 仍存在，大小、内容、SHA-256 和修改时间均未改变。
- 删除前两文件及删除后 `original.tsv` 的 SHA-256：`9ee6768c2500166728e4f30f436bcfd40d3a6f089319f8f3b1ef8c173d99e04c`。
- 引用检查：当前工作文件中的文件名引用仅见于本 README；隐藏配置目录保留原样。
- 本次仅删除 `duplicate.tsv` 并更新本 README，未修改其他目录；未重跑分析。
