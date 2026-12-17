# 确定性校验规则

审计器只做可复核检查；科学判断由 Agent 基于材料完成，并在证据表中定位。

## 1. 六要素

`hypothesis`、`variables`、`steps`、`controls`、`parameters`、`resources`、`risks` 必须存在且非空。缺一项为 issue。

## 2. 变量

每个变量必须有：

- `operational_definition`：怎样施加或测量。
- `unit`：单位。
- `measurement`：测量方法/仪器/读数。
- `range`：允许范围或取值集合。
- `kind`：`independent` / `dependent` / `group` / `confounder` / `context`。
- `evidence_refs`：指向证据表。

缺少四个核心字段是 issue；kind/evidence 未明确为 warning。

## 3. 对照

- 案例 `required_controls` 中的类型必须全部出现。
- 中英文同义名会被归一化：`空白/blank`、`阴性/negative`、`阳性/positive`、`剂量/梯度/dose`、`基线/baseline`。
- 每个对照必须写 `purpose`，说明排除哪类混杂。
- 只有空白对照会触发 warning。
- 建议补写 `level_or_dose`，明确处理水平。

## 4. 参数域

- 参数名优先精确匹配案例 `parameter_domains`；不区分大小写和下划线的近似匹配作为后备。
- `value`/`chosen`/`setting` 任选一个作为选定值。
- 有 `allowed` 时只允许集合内值；否则检查 `min <= value <= max`。
- 所有参数必须写 `source` 或 `basis`。
- 案例没有定义域时记录 warning，不得把模型推断写成案例事实。

## 5. 算术

- 从每个步骤的 `cost` 与 `duration_h` 重新求和。
- 若方案声明 `total_cost` / `total_duration_h`，与重算值不一致为 issue。
- 与案例预算、时间上限比较；超出为 issue。
- 成本与时长非数值为 issue，并按 0 继续审计，避免静默跳过。

## 6. 排期

- `schedule[]` 每条绑定 `resource_id`、`start_h`、`end_h`，半开区间 `[start, end)`。
- 预约窗口来自资源的 `booking` / `booking_windows` / `availability`，或案例顶层 `booking_contract`。
- 超出任一预约窗口为 issue。
- `depends_on` 指向的任务必须存在，且本任务开始时间不得早于前置任务结束时间。
- 同一资源并发数不得超过窗口中的最小 `capacity`。
- 超过 `deadline_h` 为 issue。

## 7. 风险

每条风险必须有：

- `failure_mode`
- `criterion`：怎样判定失败已经发生。
- `action`：立即处置。
- `stop_loss`：止损点（warning）。
- `alternative`：替代路径（warning）。

## 8. 证据

- 至少一条证据条目，否则 warning。
- 观察事实必须有 `source`、`locator`、`claim`、`quote`。
- `variables`、`steps`、`controls`、`risks` 中的引用 ID 必须能在证据表找到。
- 未确认信息不得写成 `observed_fact`。

## 9. 确认项

必须显式列出：

- `safety`
- `ethics`
- `equipment_availability`
- `expert_review`

如果写 `confirmed`，必须有证据或责任人；否则为 warning。

## 10. 修订

如果案例提供 `baseline` / `original_plans`，新方案必须提供 `changes[]`，每条包含 `field`、`from`、`to`、`reason`，建议再写 `impact_on_scope`。

## 11. 有限域修订搜索（可选）

`plan_audit.py revise` 使用案例中的 `domains`/`constants`/`derived`/`constraints`/`objectives`：

- 表达式仅支持数字、变量名、`+ - * /`、一元正负号、`ceil/floor/abs/min/max/int`。
- 不执行任意 Python、属性访问或函数调用。
- 先判断硬约束，再按目标顺序做字典序比较。
- 修订优先选择改变字段数最少的点，适合“最小改动保留原方案”的题意。
- 超出 `max_enumeration` 时明确失败，不声称完成搜索。

## 12. 状态语义

- `complete`：审计无 issue，方案可执行或明确知道缺什么。
- `partial`：已有可用产物，但仍有 issue 或未确认项。
- `blocked`：预算、时间、容量、依赖等硬约束冲突，无法在当前合同下执行。
