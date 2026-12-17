#!/usr/bin/env python3
"""validate_artifacts.py v2.0 — 完成前自检（对应 SKILL.md 第 9 节清单）。

v2 相对 v1 新增：综述六要素覆盖检查、论断类型标注计数、纳排标准版本号检查、
runlog 模式/阶段记录检查、result.json 合同完整度（警告级）；并把结果同时写
成 /app/work/self_check.json，供 build_result.py 并入 result.json.notes——
自检报告本身即是"创新证据/可核验性"的落地产物。

10 项检查（对 /app/work 产物，路径可用 SLR_WORK 覆盖）：
 1 筛选日志存在；2 排除记录条款号+理由+材料事实；3 PRISMA 一致性；
 4 综述回链无悬空；5 纳入研究质量评价覆盖；6 综述六要素逐节可见；
 7 论断类型标注（事实/推断/无法确定）；8 纳排标准版本号；
 9 runlog 含执行模式与阶段记录；10 result.json 标准字段+合同完整度（警告）。

退出码：0=全过；1=有 FAIL（警告不导致失败）。纯标准库。
"""
import csv
import json
import os
import re
import sys

WORK = os.environ.get("SLR_WORK", "/app/work")
OUT = os.environ.get("SLR_OUTPUT", "/app/output")

checks = []  # (名称, 级别 pass|warn, 通过?, 说明)


def check(name, ok, detail="", warn_only=False):
    checks.append((name, "warn" if warn_only else "pass", bool(ok), detail))


def read_csv(path):
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))
    except (OSError, csv.Error):
        return None


def read_text(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


GENERIC_REASONS = ("不相关", "无关", "质量差", "不符合要求", "not relevant", "irrelevant")


def main():
    # --- 1-2. 筛选日志 ---
    rows = read_csv(os.path.join(WORK, "04_screening_log.csv")) or []
    if not rows:
        check("筛选日志存在", False, "缺 04_screening_log.csv 或为空")
    else:
        n_round = {r.get("round") for r in rows}
        check("筛选日志存在", True, f"{len(rows)} 行（轮次: {sorted(x for x in n_round if x)}）")
        bad = [r.get("record_id", "?") for r in rows
               if r.get("final_decision") == "exclude"
               and (not r.get("triggered_criterion") or not r.get("exclusion_reason"))]
        check("排除记录均有条款号+理由", not bad, f"缺失 {len(bad)} 条: {bad[:5]}")
        generic = [r.get("record_id", "?") for r in rows
                   if r.get("final_decision") == "exclude"
                   and any(g in (r.get("exclusion_reason") or "") for g in GENERIC_REASONS)]
        check("排除理由无泛化表述", not generic, f"疑似泛化 {len(generic)} 条: {generic[:5]}")

        # --- 3. PRISMA 重算 ---
        declared = None
        text = read_text(os.path.join(WORK, "04_prisma_counts.md"))
        if text:
            m = re.search(r"最终纳入[^\d]*(\d+)", text)
            declared = int(m.group(1)) if m else None
        recomputed = sum(1 for r in rows if r.get("final_decision") == "include")
        check("PRISMA 最终纳入数一致",
              declared is not None and declared == recomputed,
              f"声明 {declared} / 重算 {recomputed}")

    # --- 4. 综述回链 ---
    ev_rows = read_csv(os.path.join(WORK, "06_evidence_table.csv")) or []
    ev_ids = {r.get("evidence_id") for r in ev_rows if r.get("evidence_id")}
    review = read_text(os.path.join(WORK, "06_review.md"))
    if review and ev_ids:
        refs = set(re.findall(r"\[(E\d{2,})\]", review))
        missing = sorted(refs - ev_ids)
        check("综述[E##]回链均有对应证据", not missing, f"悬空引用: {missing[:5]}")
        check("综述至少引用 1 条证据", len(refs) > 0, f"引用 {len(refs)} 条")
    else:
        check("综述[E##]回链均有对应证据", False, "缺 06_review.md 或证据表为空")

    # --- 5. 质量评价覆盖 ---
    q_rows = read_csv(os.path.join(WORK, "05_quality.csv")) or []
    q_ids = {r.get("record_id") for r in q_rows if r.get("record_id")}
    included = {r.get("record_id") for r in rows if r.get("final_decision") == "include"}
    no_quality = sorted(included - q_ids)
    check("纳入研究均有质量评价", not no_quality, f"缺失: {no_quality[:5]}")

    # --- 6. 综述六要素 ---
    SIX = {"问题拆解": ["问题拆解", "研究问题", "PICO", "SPIDER"],
           "检索覆盖": ["检索覆盖", "检索式", "数据库", "检索日期"],
           "证据回链": ["证据", "E##", "回链"],
           "冲突证据": ["冲突证据", "冲突"],
           "综合结论": ["综合结论", "结论"],
           "研究空白": ["研究空白", "空白"]}
    if review:
        missing_sections = [k for k, kws in SIX.items() if not any(kw in review for kw in kws)]
        check("综述六要素逐节可见", not missing_sections,
              f"未见要素: {missing_sections}" if missing_sections else "六要素齐全")

    # --- 7. 论断类型标注 ---
    if review:
        types = {t: len(re.findall(f"【{t}】", review)) for t in ("事实", "推断", "无法确定")}
        empty = [t for t, n in types.items() if n == 0]
        check("论断类型标注齐全(事实/推断/无法确定)", not empty,
              f"标注数: {types}" + (f"，缺: {empty}" if empty else ""), warn_only=True)

    # --- 8. 纳排标准版本号 ---
    criteria = read_text(os.path.join(WORK, "03_criteria.md"))
    if criteria:
        check("纳排标准含版本号", bool(re.search(r"v\d+\.\d+", criteria)),
              re.search(r"v\d+\.\d+", criteria).group(0) if re.search(r"v\d+\.\d+", criteria) else "未找到")
    else:
        check("纳排标准含版本号", False, "缺 03_criteria.md")

    # --- 9. runlog ---
    runlog = read_text(os.path.join(WORK, "runlog.md"))
    if runlog:
        has_mode = bool(re.search(r"模式|mode", runlog, re.I))
        has_phase = bool(re.search(r"阶段\s*[0-7]", runlog))
        check("runlog 含执行模式与阶段记录", has_mode and has_phase,
              f"模式记录: {has_mode} / 阶段记录: {has_phase}")
    else:
        check("runlog 含执行模式与阶段记录", False, "缺 runlog.md")

    # --- 10. result.json ---
    res = {}
    rp = os.path.join(OUT, "result.json")
    if os.path.exists(rp):
        try:
            with open(rp, encoding="utf-8") as f:
                res = json.load(f)
        except json.JSONDecodeError:
            pass
    check("result.json 存在且可解析", bool(res))
    check("result.json 含标准信封字段",
          all(k in res for k in ("case_id", "status", "uncertainty", "change_records")),
          f"实际键: {sorted(res.keys())[:8]}")
    contract_vals = (res.get("result") or {}).values() if isinstance(res.get("result"), dict) else []
    n_unknown = sum(1 for v in contract_vals if v == "unable_to_determine")
    check("output_contract 字段有确定值", n_unknown == 0,
          f"{n_unknown} 个 unable_to_determine", warn_only=True)

    # --- 汇总与报告 ---
    print("=== 自检报告 v2.0 ===")
    n_fail = n_warn = 0
    for name, level, ok, detail in checks:
        tag = "PASS" if ok else ("WARN" if level == "warn" else "FAIL")
        print(f"[{tag}] {name}" + (f" — {detail}" if detail else ""))
        if not ok:
            if level == "warn":
                n_warn += 1
            else:
                n_fail += 1
    total = len(checks)
    print(f"=== {total - n_fail - n_warn} PASS / {n_warn} WARN / {n_fail} FAIL（共 {total} 项）===")

    report = {
        "summary": f"{total - n_fail - n_warn}/{total} PASS, {n_warn} WARN, {n_fail} FAIL",
        "fail": [n for n, l, ok, d in checks if not ok and l == "pass"],
        "warn": [n for n, l, ok, d in checks if not ok and l == "warn"],
        "all": [{"name": n, "level": l, "ok": ok, "detail": d} for n, l, ok, d in checks],
    }
    try:
        os.makedirs(WORK, exist_ok=True)
        with open(os.path.join(WORK, "self_check.json"), "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
    except OSError:
        pass
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
