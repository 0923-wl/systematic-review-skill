# 证据约束型科研判读官 · 使用与方法说明

## 一句话定位

脚本计算事实，模型做出判断。本 Skill 把真实实验材料判读成趋势、异常点、可能原因、复核步骤、后续实验五段结论，并让每条结论绑定真实行号、阈值来源与可复算步骤。

## 适用与不适用

适用：拿到读数表、曲线、图谱、多 sheet 工作簿、代码或论文 PDF，需要回答趋势、异常、原因、复核、后续五问。

不适用：写实验方案全文、文献综述、论文写作、替代安全或伦理审查。材料缺什么写缺什么，不从领域标签反推数据。

## 安装与调用

把本目录安装为技能目录，运行时位于 /skills/weekly-skill。输入为 /input/case.json、/input/task.md 与题目提供的原始材料；工作目录 /app/work；最终产物 /app/output。

四步顺序：

1. 脚本写事实台账与最小骨架：
   python /skills/weekly-skill/scripts/fact_ledger.py --case /input/case.json --input-dir /input --work /app/work --output /app/output
2. 模型读 /app/work/fact-ledger.json，并亲自打开原始材料取语义证据。
3. 模型一次性覆盖写整份 /app/output/result.json：五段正文放 result 键，同一对象复制为 five_segments 键；status 据实判 complete、partial 或 blocked。
4. 脚本只读终检：
   python /skills/weekly-skill/scripts/verify_output.py --case /input/case.json --input-dir /input --work /app/work --output /app/output

第 3 步是覆盖写整份文件，不是在骨架上逐字段打补丁；骨架占位不得残留。终检只写 /app/output/output-check.json，不改写 result.json，也不因发现问题回退模型 status；issues 供模型下一轮自行修订。

## 输入与输出

case.json 的 output_contract.fields 决定 result.json 顶层必须出现哪些字段；脚本逐字段占位，不硬编码样例字段。

事实台账 /app/work/fact-ledger.json 仅含事实：sources 材料清单、columns 稳健统计、series 趋势候选量、comparisons 配对差与分组偏移、anomaly_candidates 统计候选信号、dimensions 低基数维度发现、thresholds_default 默认阈值。它不含任何判读结论、方向词或原因标签。异常候选的 reason 只写统计描述，例如 robust_z_abs 4.1 > 3.5。

result.json 顶层含 case_id、status、result、five_segments、six_elements、evidence、uncertainty、routing、change_record。五段每条按证据四要素填写：locator、threshold.source、derivation，原因候选另加 caveat（混杂、相关不等于因果、判别性实验）。六要素为假设与变量、对照组、设备材料批次、时间成本、参数范围、风险异常；缺项写 not_provided 或 needs_confirmation。

output-check.json 含 ok、status_preserved、issues、stats。issues 的 severity 为 error 或 warning；占位话术与未登记数值属 warning 候选信号，由 QA 语义裁决，脚本不据此否定结论。

## 关键方法

七步：锁定问题与变量、建立可比较基线、先估自然波动再判异常、异常绑定真实维度、候选归因加排除过程、复核拆成可执行动作、后续实验针对证据缺口。

五个必避陷阱：趋势写成读数复述、正常波动当异常、异常归错对象、原因无排除过程、复核不可执行。正反对照见 SKILL.md 正文与 references/interpretation-method.md。

证据四要素见 references/evidence-and-output.md；材料解析边界与降级矩阵见 references/material-handling.md。references 按需读取，不默认全载。

## 运行稳定与自测

纯标准库自测：python -B tests/smoke_test.py。覆盖多字母列、多 sheet、分组维度发现、配对差、稳健统计、行号定位、事实台账零判读字段、最小骨架状态、终检只读性、幂等与端到端流程。

幂等：同一输入两次运行，事实台账与骨架逐字节一致（无时间戳与随机值）。终检连续运行两次，输出检查文件逐字节一致。

## 依赖与限制

默认仅 Python 标准库，无需第三方包；依赖策略见 requirements.txt。openpyxl 与 PyYAML 为可选增强，缺失不影响脚本。PDF、图片、曲线与图谱需平台工具取语义证据，缺失写 unparsed_material 与 needs_confirmation。XLSX 合并单元格只有锚点格有值，其余按缺失处理。材料缺失、单位不一致、重复不足、对照缺失、超量程饱和、结论冲突六类降级写入 uncertainty。

## 失败处理

材料解析失败：对应 sources 标 unparsed，错误写入 /app/work/input-errors.json，stderr 显式报错，仍保留最小骨架与已解析部分。result.json 缺失或损坏：终检报错并非零退出，不改动任何现有文件。任何失败都不编造数据、重复数或对照。
