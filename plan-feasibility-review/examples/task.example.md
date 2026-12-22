# 示例任务（接口演示，非官方案例）

对 `case.example.json` 中的三份候选实验方案做可行性审查：

1. 逐项核对七类约束（假设与变量、对照组、设备材料、时间成本、参数范围、风险与异常、伦理与安全）；
2. 将方案用到的设备/材料与资源合同比对，区分"已具备/可外协/需采购/不具备"；
3. 按步骤重算成本与时长，核对预算/工期硬阈值，核对样本来源与伦理进度；
4. 检查每个失败模式的判据、处置、降级路径、替代方案和转人工节点；
5. 对三份候选方案给出可执行结论（可行/有条件可行/阻塞），写清条件与阻塞项；
6. 生成 result.json，保留 output_contract 字段，并能被独立复核。

调用：

```bash
python3 /skills/weekly-skill/scripts/feasibility_review.py all \
  --case /input/case.json --work /app/work --output /app/output
python3 /skills/weekly-skill/scripts/feasibility_review.py verify-output \
  --output /app/output --case /input/case.json
```

**说明**：本文件是接口演示，不代表平台正式案例，也不提供任何预写答案。示例中的数字为接口演示，不代表真实厂商报价或已批准的实验方案。
