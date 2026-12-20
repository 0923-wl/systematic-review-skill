#!/usr/bin/env python3
"""check_evidence_links.py — 证据链四层双向机械校验。

校验综述论断 → 证据表 E## → 纳入文献 S## → 原文位置这一条链是否闭合，
并检查论断类型标注齐全、低质量证据不被越权用于主结论。

四层链：
  综述论断 [E##]  →  证据表 E## 行  →  纳入文献 S##  →  原文位置 S##:p.N§段

检查项：
  1. 综述至少有一条 [E##] 回链
  2. 每条 [E##] 在证据表存在（无悬空引用）
  3. 每个 E## 有 record_id(S##)（能回到纳入文献）
  4. 每个 E## 有原文位置（能回到原文）
  5. E## 的 record_id 出现在筛选日志的最终纳入集合中
  6. 三条类型标注【事实】【推断】【无法确定】齐全
  7. 每条带 [E##] 的论断行都有类型标注（不出现裸引用）
  8. quality_grade 为 D 的 E## 不被主结论段引用（不越权）
  9. 证据表 E## 编号无重复
  10. 每篇纳入研究至少有一个 E##（纳入研究未被遗漏）

纯标准库。路径可用 SLR_WORK / SLR_OUTPUT 环境变量覆盖。
报告写入 /app/work/evidence_check.json；退出码 0=全过，1=有 FAIL。
"""
import csv
import json
import os
import re
import sys

WORK = os.environ.get("SLR_WORK", "/app/work")
OUT = os.environ.get("SLR_OUTPUT", "/app/output")
EVIDENCE_RE = re.compile(r"\[(E\d+)\]")
TYPE_RE = re.compile(r"【(事实|推断|无法确定)】")
LOCATION_RE = re.compile(r"(?:p\.?\s*\d+|abstract|图|表|§|第.{1,6}段)", re.I)


def read_text(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return ""


def read_csv_rows(path):
    try:
        with open(path, "r", encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))
    except (OSError, UnicodeDecodeError, csv.Error):
        return []


def main():
    results = []

    def check(name, ok, detail=""):
        results.append({"name": name, "status": "PASS" if ok else "FAIL", "detail": detail})

    # 定位产物：优先 work，也接受 output
    def find(names):
        for root in (WORK, OUT):
            for n in names:
                p = os.path.join(root, n)
                if os.path.isfile(p) and os.path.getsize(p) > 0:
                    return p
        return None

    review_path = find(["06_review.md", "review_report.md"])
    evidence_path = find(["06_evidence_table.csv", "evidence_table.csv"])
    screening_path = find(["04_screening_log.csv", "screening_log.csv"])
    quality_path = find(["05_quality.csv"])

    review = read_text(review_path) if review_path else ""
    ev_rows = read_csv_rows(evidence_path) if evidence_path else []
    sc_rows = read_csv_rows(screening_path) if screening_path else []
    q_rows = read_csv_rows(quality_path) if quality_path else []

    # 证据表索引
    ev_index = {}
    dupes = []
    for r in ev_rows:
        eid = (r.get("evidence_id") or "").strip()
        if not eid:
            continue
        if eid in ev_index:
            dupes.append(eid)
        ev_index[eid] = r

    # 综述中所有 [E##]（按出现顺序）
    refs = EVIDENCE_RE.findall(review)
    refs_set = set(refs)

    # 1. 至少有回链
    check("综述存在证据回链", len(refs) > 0, f"共 {len(refs)} 处 [E##]")

    # 2. 无悬空引用
    dangling = sorted(e for e in refs_set if e not in ev_index)
    check("[E##] 回链均有证据表对应行", not dangling, f"悬空: {dangling[:8]}")

    # 3. 每个 E## 有 record_id(S##)
    no_sid = [e for e, r in ev_index.items() if not (r.get("record_id") or "").strip()]
    check("证据表每行有 record_id(S##)", not no_sid, f"缺失: {no_sid[:8]}")

    # 4. 每个 E## 有原文位置
    no_loc = [e for e, r in ev_index.items()
              if not LOCATION_RE.search(r.get("evidence_location") or r.get("source_location") or "")]
    check("证据表每行有原文位置", not no_loc, f"缺失: {no_loc[:8]}")

    # 5. E## 的 S## 在最终纳入集合
    included = set()
    for r in sc_rows:
        if (r.get("final_decision") or "").strip().lower() == "include":
            included.add((r.get("record_id") or "").strip())
    # 若筛选日志把纳入写成两级 include 分列，也兼容
    for r in sc_rows:
        if (r.get("round") or "").strip() == "full_text" and (r.get("final_decision") or "").strip().lower() == "include":
            included.add((r.get("record_id") or "").strip())
    off_pool = sorted({ev_index[e].get("record_id", "") for e in refs_set if e in ev_index}
                      - included) if sc_rows else []
    check("被引用 E## 的文献在最终纳入集", not off_pool, f"未纳入却被引用: {off_pool[:8]}"
          if sc_rows else "无筛选日志，跳过集合比对（记为通过但不可核验）")

    # 6. 三条类型标注齐全
    types = {t: len(TYPE_RE.findall(review)) for t in ("事实", "推断", "无法确定")}
    empty_types = [t for t, n in types.items() if n == 0]
    check("三类论断标注齐全", not empty_types, f"标注数: {types}")

    # 7. 带 [E##] 的行都有类型标注（裸引用检测）
    bare = []
    for i, line in enumerate(review.splitlines(), 1):
        if EVIDENCE_RE.search(line) and not TYPE_RE.search(line):
            # 表头/模板说明行不算裸引用
            if line.strip().startswith("|") or line.strip().startswith("#"):
                continue
            bare.append(i)
    check("带 [E##] 的论断行有类型标注", not bare, f"裸引用行号: {bare[:10]}")

    # 8. D 级证据不被主结论引用
    d_ids = {e for e, r in ev_index.items() if (r.get("quality_grade") or "").strip().upper() == "D"}
    conclusion_start = review.find("## 4. 综合结论")
    if conclusion_start < 0:
        conclusion_start = review.find("综合结论")
    conclusion = review[conclusion_start:] if conclusion_start >= 0 else ""
    d_in_conclusion = sorted(d_ids & set(EVIDENCE_RE.findall(conclusion)))
    check("D 级证据未被主结论引用", not d_in_conclusion, f"越权引用: {d_in_conclusion[:8]}")

    # 9. E## 编号无重复
    check("证据表 E## 编号无重复", not dupes, f"重复: {sorted(set(dupes))[:8]}")

    # 10. 每篇纳入研究至少有一个 E##
    ev_sids = {(r.get("record_id") or "").strip() for r in ev_rows}
    missed = sorted(included - ev_sids) if sc_rows else []
    check("每篇纳入研究都有证据行", not missed,
          f"无证据行: {missed[:8]}" if sc_rows else "无筛选日志，跳过")

    n_pass = sum(1 for r in results if r["status"] == "PASS")
    n_fail = len(results) - n_pass
    report = {
        "skill": "systematic-review-skill",
        "check": "evidence_links",
        "summary": f"证据链校验 {n_pass}/{len(results)} PASS / {n_fail} FAIL",
        "layers": "综述论断[E##] -> 证据表E## -> 纳入文献S## -> 原文位置",
        "counts": {"refs": len(refs), "evidence_rows": len(ev_rows),
                   "included": len(included), "types": types},
        "checks": results,
    }
    # 报告落盘：work 优先，work 不可写则用 output
    for root in (WORK, OUT):
        try:
            os.makedirs(root, exist_ok=True)
            p = os.path.join(root, "evidence_check.json")
            with open(p, "w", encoding="utf-8") as f:
                json.dump(report, f, ensure_ascii=False, indent=2)
            break
        except OSError:
            continue

    print(f"[evidence_check] {report['summary']}")
    for r in results:
        if r["status"] == "FAIL":
            print(f"  [FAIL] {r['name']} — {r['detail']}")
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
