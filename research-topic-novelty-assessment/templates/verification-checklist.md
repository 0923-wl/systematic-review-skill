# 交付前核验清单

1. `python3 -B scripts/topic_facts.py --case /input/case.json --input-dir /input --work /app/work --output /app/output` 成功落盘。
2. `/app/work/facts.json` 的 `unparsed_materials` 已逐项由 Agent 读取或记入 `uncertainty.unresolved`。
3. 四项交付 `result.problem_definition` / `prior_work_comparison` / `novelty_assessment` / `feasibility_assessment` 齐全且相互一致。
4. 六类内容 `six_contents` 齐全；每条判断有 `locator` 且指向 `/input` 中真实文件。
5. 每条创新声明有四类之一、覆盖状态与范围限定语。
6. `conflicting_evidence` 登记了事实层检出的相反/局限证据，并写明取舍理由。
7. 可行性五前提逐项有来源或明确标为假设，顶层给条件与失败风险。
8. `uncertainty` 写清冲突、偏倚、空白、无法确定项与范围边界。
9. `topic_validate.py audit` 与 `verify-output` 均返回 `0`。
10. 提交包只含 UTF-8 文本文件，无凭证、无二进制、无符号链接、无案例名写死。
11. `GITHUB_URL.txt` 第一行指向公开可访问的作品目录，并用未登录浏览器确认。
