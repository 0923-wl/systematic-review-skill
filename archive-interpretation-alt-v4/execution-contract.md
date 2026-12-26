# 执行契约（唯一必读）

所有路径为绝对路径；脚本目录为 `/skills/weekly-skill/scripts`，只用标准库。路径解析不依赖调用时的工作目录。

## 四条命令

```bash
python3 /skills/weekly-skill/scripts/interp_bootstrap.py --case /input/case.json --input-dir /input --work /app/work --output /app/output
python3 /skills/weekly-skill/scripts/interp_audit.py audit --case /input/case.json --result /app/output/result.json --work /app/work --output /app/output
python3 /skills/weekly-skill/scripts/interp_audit.py refine --case /input/case.json --work /app/work --output /app/output
python3 /skills/weekly-skill/scripts/interp_audit.py verify-output --case /input/case.json --output /app/output
```

## 五个路径

`/input/case.json`（输入契约）、`/input/task.md`（任务说明）、`/app/work/analysis.json`（脚本读取面）、`/app/work/refinement.json`（模型补丁）、`/app/output/result.json`（契约主产物）。

## 补丁 schema 摘要

严格 UTF-8 JSON 对象，不超过 2048 字节，不含注释或代码围栏。顶层白名单：`status_request`、`trend`、`anomaly_points`、`possible_causes`、`verification_steps`、`followup_experiments`、`six_elements`、`changes_note`。分段数组按 id 合并；白名单外字段忽略并记 warning，不中断。完整白名单以 `../templates/refinement-patch.json` 为唯一事实源。

`status_request` 只能是 `complete` 的请求；`evidence_strength` 只能是 strong、moderate、weak。排除证据合法形态：带真实定位的已查证据，或只有 claim 与 `not_yet_excluded` 状态、不带 locator 的未排除项；禁止伪造 locator。`six_elements` 中每个 `pending_source_read` 槽位若要求升级状态，必须补足内容并给出指向真实文件的 evidence.locator。

## 状态闸门（逐字规则）

```
status=complete：仅当①五段全部非空；②每条数值结论的 `locator` 指向真实存在的文件与行；③`derivation` 与 `threshold.source` 齐全；④原因候选均带 `caveat` 且强度有序；⑤`refinement.json` 中所有 `pending_source_read` 槽位已由真实材料补足；⑥审计 `issues=0` 且 `output-check.json.ok=true`。
status=partial：确定性初稿默认值；或上述任一条件未满足。必须写清限制与未决项。
status=blocked：输入目录下没有任何可解析的真实数据文件，也无替代数据源。
模型只能在补丁中**请求** `complete`；最终状态由脚本闸门决定。
```

## 退出码与安全底线

audit / refine / verify-output 返回 0 表示无 issue，2 表示有 issue 但产物已生成，1 表示运行错误。bootstrap 恒产出合法 partial（无数据为 blocked），它本身就是完整交付；若补丁缺失、过大、JSON 非法、字段类型错误、枚举越界或运行时异常，`refine` 写 patch-error.json、保留原 result.json 字节不变并以 2 退出，绝不覆盖为空或损坏产物。
