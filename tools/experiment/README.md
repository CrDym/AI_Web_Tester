# 对照实验工具

配套文档：[`docs/experiment-plan.md`](../../docs/experiment-plan.md)

用来回答一个问题：**用意图 + AI 自愈代替 selector，到底带来什么、代价是什么。**

## 目录

```
tools/experiment/
├── site/index.html      # 实验靶场：同一业务，三种渲染变体
├── serve.py             # 极简静态服务器（标准库，无依赖）
├── cases.py             # 三组用例定义（A 纯 selector / B 纯意图 / C 混合）
├── run.py               # 跑批脚本
└── test_experiment.py   # 靶场与用例的自测，不调模型
```

## 靶场变体

靶场通过 URL 参数切换版本，用来模拟“页面改版”：

| URL | 变体 | 对 selector 的影响 |
| --- | --- | --- |
| `/` | 默认 | 原始 id，selector 有效 |
| `/?variant=mild` | 温和改版 | id 全部改名 + 多包一层容器 → selector 失效，但页面结构还在 |
| `/?variant=aggressive` | 激进改版 | id 全无 + `<button>` 换成 `<div role="button">` → selector 彻底失效 |
| `/?bug=save-noop` | 注入缺陷 | “保存”静默失败且不报错，用于测误报 |

三种变体下页面**都能被正常人走完**——这是前提，否则测的是“页面坏了”而不是“改版了”。

## 快速开始

```bash
# 启动靶场，浏览器打开 http://127.0.0.1:8899/
./venv/bin/python tools/experiment/serve.py

# 跑 A 组（纯 selector，零 token）在三个变体下的表现
./venv/bin/python tools/experiment/run.py

# 只看某个变体
./venv/bin/python tools/experiment/run.py --variant aggressive

# 查看 B/C 组用例定义（通过控制台导入后运行，会消耗 token）
./venv/bin/python tools/experiment/cases.py --emit-bc

# 自测（靶场 + 用例结构，不调模型）
./venv/bin/python -m pytest tools/experiment/test_experiment.py -q
```

## 当前冒烟结论（仅 A 组，零 token）

| 变体 | A 组结果 | 说明 |
| --- | --- | --- |
| default | 通过 | selector 有效 |
| mild | 失败 | 仅改 id 与容器层级，传统写法就崩了 |
| aggressive | 失败 | 结构与标签都变了 |
| default + `bug=save-noop` | 失败（正确发现） | 断言抓住了“保存没生效” |

这说明基线是可靠的：A 组会因改版而失败，也能发现真实缺陷。

## 尚未完成

B/C 组需要真实 LLM 调用，按当前计划**先不跑**。等确认 A 组管线无误后，再决定是否投入 token 做完整对照。

完整实验需要补齐：
- B/C 组在三个变体下的通过情况
- 修复成本（人工耗时）
- token 与时间开销
- 误报率对比（尤其 B/C 在 `bug=save-noop` 下会不会仍然报通过）
