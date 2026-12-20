# 证据卡填写模板

复制下面四行到每条结论末尾，逐行填实。示例仅为演示，规则本身领域无关，非官方案例答案。

## 填写模板

locator：文件绝对路径、sheet 名、列名、物理行号；论文场景写页码、章节、表名或图号。

threshold.source：案例给定阈值并写出处，或默认稳健规则并写规则名与默认值。

derivation：输入行号与数值，套用规则，得到结论值；第二人可按步骤重算。

caveat：原因候选必填，写混杂因素、相关不等于因果、能区分该候选的判别性实验；其他段有限制也写。

## 好卡示例

判断：第 7 行相对同通道重复中位数偏离较大。

locator：输入材料 table 表 signal_reading 列第 7 行，channel 列同行为 C2。

threshold.source：默认稳健规则，稳健 z 阈值 3.5，IQR 系数 1.5。

derivation：第 7 行读数减全列中位数 0.21，除以 1.4826 乘 MAD 得 4.1，大于 3.5。

caveat：统计偏离不等于实验异常；通道归属来自 channel 列；混杂因素为孔位与加样顺序；判别性实验是交叉通道随机化重跑。

## 坏卡示例

判断：某点明显异常。

locator：数据在表格里。

threshold.source：空。

derivation：按统计方法判断。

caveat：空。

坏卡的四要素全部不可复算，不得据此判 complete。

## 自查

- 每条数值结论都有 locator、threshold.source、derivation。
- 每条原因候选另有 caveat，且含混杂、相关不等于因果、判别性实验。
- 行号与事实台账 location 一致；阈值来源不是空话。
