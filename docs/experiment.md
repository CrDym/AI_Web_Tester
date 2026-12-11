# 对照实验：阶段性发现（2026-12-11）

> 状态：**未完成**。只有 A 组跑完，B 组只跑了默认版本。
> 结论尚不足以判断方向，但已暴露两个实际缺陷，其中一个已修。

## 已跑的部分

模型：`glm-5.3`（.env 里原写的 `gpt-6.1-sol` 在网关上不存在）

| 组 | 变体 | 结果 | 自愈次数 | 耗时 | tokens |
| --- | --- | --- | --- | --- | --- |
| A（纯 selector） | default | 通过 | — | 2s | — |
| A | mild | 失败 | — | 31s | — |
| A | aggressive | 失败 | — | 31s | — |
| A | default + 注入 bug | 失败（正确发现） | — | — | — |
| B（纯意图） | default | **失败** | 4 | 98s | 2799 |

## 关键发现

### 1. 纯 selector 极脆弱（预期之内）

只把 id 改个名字（`#login` → `#btn-submit`）并多包一层 div，A 组立刻失败。
这正是自愈要解决的问题。

### 2. 纯意图能定位到元素，但整条用例仍失败

B 组前 3 步都靠 AI 成功定位：
- 第 1 步：AI 自己找回了 `#username`（模型认为这是最稳定的写法）
- 第 2 步：找回 `#password`
- 第 3 步：找到登录按钮，给出 `[ai-id="9"]`

**第 4 步失败**：模型返回了**空内容**（`len=0`）。

值得注意的是：同样的意图我单独复现了 3 次，模型每次都正常返回合法 JSON
（`finish_reason: stop`，内容完整）。所以空响应是**偶发**的，但足以让整条用例失败。

### 3. Token 统计一直是 0（已修）

排查 B 组时发现：`run_context.set_current_test()` 从未被调用。

原因：`ai_tester/pytest_fixtures.py` 定义了自己的 `page` fixture，
但 **`pytest-playwright` 也提供同名 fixture 且加载更晚**，覆盖了我们的定义。
于是 `set_current_test` 不执行 → 所有 AI 事件拿不到 nodeid → token 汇总恒为 0、
报告里也看不到 LLM 事件。

修复：改用 `autouse=True` 的 fixture 记录 nodeid，与 `page` 解耦。
修复后同样的运行能正确记录 2799 tokens。

这个缺陷和自愈本身无关，**所有历史运行记录的 token 统计都是不准的**。

### 4. 自愈的可用性依赖模型输出的稳定性

第 4 步的空响应说明：把每一步的元素定位都交给 LLM，会引入
「模型偶发返回空内容」这类新的失败来源。这是纯 selector 方案没有的风险。

## 尚未验证

- B/C 组在 `mild` / `aggressive` 变体下的表现
- 误报测试：注入 bug 时，B/C 会不会因为自愈而「假装通过」
- 修复成本与 token 成本的横向对比

## 阶段性判断

1. **A 组基线可靠**：会因改版失败，也能发现真实缺陷。
2. **纯意图可行但不稳**：3/4 步成功，失败原因是模型偶发空响应，不是定位能力不足。
3. **Token 统计缺陷已修复**，此前所有运行的 token 数据不可信。
4. 完整结论需要跑完 B/C 组的所有变体，尤其**误报测试**才是决定性的。

## 复现方式

```bash
./venv/bin/python tools/experiment/run.py                      # A 组
./venv/bin/python tools/experiment/run_ai.py --group B --variant default --model glm-5.3
```
