# 最小调用示例（示意，不是正式案例结果）

本目录是**接口示意**，用于说明 `case.json` → `deck-spec.json` → `result.json` 的完整调用流程。
所有内容均为合成材料、明确标注 EXAMPLE，**不含任何正式测试案例、白板或预先写好的答案**。

## 三步接口流程

```bash
export SKILL_ROOT=/skills/weekly-skill
# 1) 用本目录的 case.json 和一段合成材料作为 /input，跑 init
python3 "$SKILL_ROOT/scripts/deckstudio.py" init \
  --case /input/case.json --input /input --work /app/work --output /app/output
# 2) init 已用 ESS 写出完整 /app/work/deck-spec.json（字段形状可参考 examples/deck-spec.json）；
#    可只审阅、可精修、可完全跳过
# 3) 跑 build 与 verify
python3 "$SKILL_ROOT/scripts/deckstudio.py" build \
  --spec /app/work/deck-spec.json --case /input/case.json --input /input \
  --work /app/work --output /app/output
python3 "$SKILL_ROOT/scripts/deckstudio.py" verify --output /app/output --case /input/case.json
```

## 一键端到端示例（合成数据，在临时目录内运行）

```bash
python3 "$SKILL_ROOT/scripts/deckstudio.py" seedcheck   # 零写作端到端（ESS 保证）
python3 "$SKILL_ROOT/scripts/deckstudio.py" selftest    # 精修路径端到端
```

`seedcheck` / `selftest` 使用合成论文（明确标注），会真实生成 PPTX、逐页预览、证据映射表、
金标准、六方向特征量、内部消融、24 项门禁报告与复跑清单，
用于验证接口与完整使用流程，**不冒充正式案例结果**。

## 文件

| 文件 | 说明 |
|---|---|
| `case.json` | 示意输入契约：case_id、output_contract、听众、时长、页数 |
| `deck-spec.json` | 示意页级规格：两页的字段形状（真实运行需按材料填满页数） |
| `result.json` | 示意输出的字段形状，状态与内容均标注 EXAMPLE |
