#!/usr/bin/env python3
"""validate_artifacts.py — 完成前自检（对应 SKILL.md 第 7 节清单）。

检查（对 /app/work 下的产物，路径可用 SLR_WORK 覆盖）：
1. 排除记录是否都有条款号与理由；
2. PRISMA 计数是否与筛选日志重算一致；
3. 综述中的 [E##] 回链是否都存在于证据表；
4. 纳入研究是否都有质量评价记录；
5. result.json 是否存在且含 case_id / status / uncertainty / change_records。

退出码 0 = 全部通过；1 = 有失败项（逐项打印 FAIL/PASS）。
纯标准库。
"""
import csv
import json
import os
import re
import sys

WORK = os.environ.get("SLR_WORK", "/app/work")
OUT = os.environ.get("SLR_OUTPUT", "/app/output")

checks = []  # (名称, 通过?, 说明)


def check(name, ok, detail=""):
    checks.append((name, bool(ok), detail))


def read_csv(path):
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def main():
    # --- 1. 筛选日志：排除必须有条款号与理由 ---
    rows = read_csv(os.path.join(WORK, "04_screening_log.csv")) or []
    if not rows:
        check("筛选日志存在", False, "缺 04_screening_log.csv 或为空")
    else:
        check("筛选日志存在", True, f"{len(rows)} 行")
        bad = [r.get("record_id", "?") for r in rows
               if r.get("final_decision") == "exclude"
               and (not r.get("triggered_criterion") or not r.get("exclusion_reason"))]
        check("排除记录均有条款号+理由", not bad, f"缺失 {len(bad)} 条: {bad[:5]}")
        # --- 2. PRISMA 重算 ---
        prisma_path = os.path.join(WORK, "04_prisma_counts.md")
        declared = None
        if os.path.exists(prisma_path):
            text = open(prisma_path, encoding="utf-8").read()
            m = re.search(r"最终纳入[^\d]*(\d+)", text)
            declared = int(m.group(1)) if m else None
        recomputed = sum(1 for r in rows
                         if r.get("final_decision") == "include")
        check("PRISMA 最终纳入数一致",
              declared is not None and declared == recomputed,
              f"声明 {declared} / 重算 {recomputed}")

    # --- 3. 综述回链 [E##] 必须存在于证据表 ---
    ev_rows = read_csv(os.path.join(WORK, "06_evidence_table.csv")) or []
    ev_ids = {r.get("evidence_id") for r in ev_rows}
    review_path = os.path.join(WORK, "06_review.md")
    if os.path.exists(review_path) and ev_ids:
        text = open(review_path, encoding="utf-8").read()
        refs = set(re.findall(r"\[(E\d{2,})\]", text))
        missing = sorted(refs - ev_ids)
        check("综述[E##]回链均有对应证据", not missing, f"悬空引用: {missing[:5]}")
    else:
        check("综述[E##]回链均有对应证据", False, "缺 06_review.md 或证据表为空")

    # --- 4. 纳入研究都有质量评价 ---
    q_rows = read_csv(os.path.join(WORK, "05_quality.csv")) or []
    q_ids = {r.get("record_id") for r in q_rows}
    included = {r.get("record_id") for r in rows if r.get("final_decision") == "include"}
    no_quality = sorted(included - q_ids)
    check("纳入研究均有质量评价", not no_quality, f"缺失: {no_quality[:5]}")

    # --- 5. result.json 标准字段 ---
    result_path = os.path.join(OUT, "result.json")
    res = {}
    if os.path.exists(result_path):
        try:
            res = json.load(open(result_path, encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    check("result.json 存在且可解析", bool(res))
    check("result.json 含 case_id/status/uncertainty/change_records",
          all(k in res for k in ("case_id", "status", "uncertainty", "change_records")),
          f"实际键: {sorted(res.keys())[:8]}")

    # --- 汇总 ---
    print("=== 自检报告 ===")
    failed = 0
    for name, ok, detail in checks:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
        failed += 0 if ok else 1
    print(f"=== {len(checks) - failed}/{len(checks)} 通过 ===")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
