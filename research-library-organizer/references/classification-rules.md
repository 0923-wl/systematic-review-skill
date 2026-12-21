# 分类、标签与命名规则

## 文档类型（doc_type）

按优先级匹配文件名 + 元数据文本（含 DOI/arxiv id）：

| 类型 | 触发词 |
|---|---|
| preprint | preprint, arxiv, bioarxiv, chemrxiv, ssrn, working paper；或 arxiv_id 字段；或 DOI 含 arxiv |
| thesis | thesis, dissertation, 学位论文, 毕业论文, phd |
| conference | conference, proceedings, 会议, icml, neurips, acl, cvpr |
| supplement | supplement, supporting, appendix, si-, 补充材料, 附录 |
| dataset | dataset, 数据集, raw data；或扩展名 csv/tsv/xlsx/xls/json/npz/npy/parquet/zip/h5 |
| scan | scan, 扫描, ocr；或扩展名 png/jpg/jpeg/tif/bmp |
| journal_article | 有 journal 字段 |
| unknown | 以上都不命中 |

## 目录层级

`organized/<doc_type>/<year>/<topic>/`

- 归档副本走 `organized/_archive/<doc_type>/<year>/<topic>/`，不删除原件。
- year 取元数据年份，缺失写 `undated`。
- topic 取受控主题词表首个命中项，缺失写 `uncategorized`。

## 受控主题词表（topic vocabulary）

| topic | 关键词（中英） |
|---|---|
| materials | material, polymer, catalyst, battery, crystal, 材料, 催化, 电池, 晶体 |
| biology | protein, gene, cell, enzyme, 蛋白, 基因, 细胞, 酶 |
| physics | quantum, photon, magnet, optical, 量子, 光子, 磁, 光学 |
| chemistry | reaction, synthesis, molecule, 反应, 合成, 分子, 化学 |
| computing | algorithm, machine learning, neural, data, 算法, 机器学习, 神经, 数据 |
| medicine | clinical, patient, disease, 临床, 患者, 疾病, 医学 |

标签 = 主题标签 + 类型标签 + `year:YYYY`；去重、排序，避免标签爆炸。同义合并靠统一映射到同一 topic 键；上下位关系体现在 topic 键的粗粒度上。

## 命名模板

默认 `{author}_{year}_{title}`，可用 `--template` 覆盖，支持占位符：
`{author}` `{year}` `{title}` `{doi}` `{type}`。

降级规则：
- 缺作者 → `NOAUTHOR`；缺年份 → `ND`；缺标题 → 用文件名词干，仍缺 → `NOTITLE`；缺 DOI → `NODOI`。
- 所有字段经 slugify：NFKC 归一化、保留 CJK 字母数字、非法字符替换为 `_`、压缩空格、超长截断（author 40 / year 10 / title 70 / doi 60）。
- 占位符是显式标记，不是编造的元数据。

## 归属依据（rationale）

每条分类写 `doc_type=...; year=...; topic=...`，若标题来自文件名则注明 `title from filename (not verbatim source)`；若元数据全缺则注明 `all metadata missing; kept as unclassified-evidence`。证据指针指向 inventory 中该文件的 metadata 与 sha256。
