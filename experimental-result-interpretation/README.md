# 实验结果判读与异常归因 Skill

一个可被 Agent 调用的实验结果判读 Skill：把真实读数、曲线、图谱与日志转换成趋势、异常点、可能原因、复核步骤、后续实验建议五段可复算结论。

## 快速开始

1. 平台安装本目录为 Skill，脚本位于 `/skills/weekly-skill/scripts`。
2. 按 SKILL.md 的硬性顺序执行四个命令：bootstrap、audit、refine、verify-output。
3. 模型只读真实材料并写不超过 2KB 的 JSON 补丁，不重写整份结果。
4. 以 output-check 的 ok 为最终门槛；补丁失败时保留 bootstrap 的合法 partial。

## 文件结构

```
SKILL.md                      入口：触发词、执行顺序、五段契约、状态语义
scripts/interp_core.py        纯标准库解析与稳健统计底座
scripts/interp_bootstrap.py   确定性判读、证据卡、摘要、先落盘
scripts/interp_audit.py       audit / refine / verify-output 三子命令
references/execution-contract.md  唯一必读参考
references/                   其余判读规则、安全、字段、审计、形态
templates/refinement-patch.json   补丁白名单（refine 唯一事实源）
templates/                    结果骨架、复核清单、评审表
examples/                     接口示例，均非官方案例答案
tests/test_interp.py          12 项回归测试
```

## 运行测试

```bash
python3 tests/test_interp.py
```

## 设计原则

确定性初稿状态为 partial；只有真实材料补足科学判断且审计无 issue 才允许升级 complete。每条结论带真实定位、可复算推导与阈值来源；原因按证据强度排序且声明相关不等于因果；复核动作可执行。不写死案例名，不补造数据、对照或平台结果，不提交二进制、符号链接或凭证。
