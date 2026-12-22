# 资源四态核验（Resource Reconciliation）

题面突破方向 2：把方案中的设备型号、精度、附件、耗材规格与现有条件清单比对，区分四种状态。

## 四态定义

| 状态 | 含义 | 判定关键词（case.resources.<id>.status / availability / 文本） | 对结论的影响 |
|-|-|-|-|
| `已具备` | 现成可用 | 已具备 / available / in_house / ready / 具备 | 满足 |
| `可外协` | 本单元没有，但可委托外部平台 | 可外协 / outsourc / external / core facility | 满足（注：需排外协档期） |
| `需采购` | 可购买，取决于货期 | 需采购 / procure / purchase / order / 待到货 / lead time | **条件**：核对货期是否赶得上排期 |
| `不具备` | 当前条件下无法获得 | 不具备 / unavailable / missing / 无 | **阻塞**：须外协或改设计 |

另有 `needs_confirmation`：状态字段存在但未标注可用性——不默认满足，列为待确认。

## 关键正确性：需采购 ≠ 不具备

把"需采购"误判为硬阻塞会否定本可执行的方案；把"不具备"误判为可采购会放行无法开工的方案。`reconcile_resources` 严格按状态字段区分：

- E2 检查项：只有出现 `不具备` 才 `not_satisfied`（阻塞）；仅 `需采购`/`needs_confirmation` 时是 `needs_confirmation`（条件），并在 reason 中列出需核对货期的设备；全部为已具备/可外协才 `satisfied`。

## 匹配规则

1. 遍历 `plan.steps[].equipment_id`，与 `case.resources` 键精确匹配；
2. 精确失败时做大小写不敏感的子串模糊匹配；
3. 仍找不到时查 `plan.resources`，标 `needs_confirmation`（"资源合同中未找到"）；
4. 步骤的 `resources[]`（试剂/耗材）按名称匹配合同，未在清单中标 `needs_confirmation`；
5. 按 (item, status) 去重。

## 输出结构

```json
{
  "item": "tube_furnace",
  "requested": "OTF-1200X",
  "status": "需采购",
  "basis": "资源合同标注需采购/有货期",
  "locator": "case.resources.tube_furnace",
  "source": "case.resources"
}
```

每条含 `locator` 指向判定依据，满足可核验性要求。Agent 补证据时应把采购记录（货期）写入 `basis` 与 verdict 的 `conditions`。
