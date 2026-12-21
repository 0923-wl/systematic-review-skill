# 去重与版本区分

## 三组判据

1. **exact_duplicate**：sha256 完全相同 → 内容逐字节一致，保留一份，其余归档。
2. **same_doi**：DOI 归一化（小写、去尾部标点）相同 → 同一作品的多次下载或不同版本。
3. **same_work**：标题归一化（NFKC、去标点空白）+ 年份 + 作者前 40 字符相同 → DOI 缺失时的兜底重复检测。

## 保留决策（确定性排序）

对每组按 `(-score, size)` 排序，`score`：
- 有 DOI +3
- 有 journal +2
- 文件名不含 preprint/arxiv +1

分数最高者保留（key）；其余进 archive。这保证换一批文件重跑得到一致决策。

## 版本阶段判定

对每份成员，从文件名 + note 判定 stage：
- `preprint`：arxiv / preprint / v1 / v2 / working
- `supplement`：supplement / appendix / si- / 补充
- `revised`：revised / r1 / r2 / 修订 / corrigendum
- `published`：有 journal 字段
- `unknown`：以上都不命中

## 不误删原则

- `action = archive_not_delete`：重复与旧版本只移动到 `_archive/`，原件（copy 模式下）始终保留。
- 归档决策写进 dedupe.json 的 version_decisions，含每份的 stage 与判定来源。
- 目标目录已存在同名但内容不同的文件 → conflict，双方都保留，绝不覆盖。
