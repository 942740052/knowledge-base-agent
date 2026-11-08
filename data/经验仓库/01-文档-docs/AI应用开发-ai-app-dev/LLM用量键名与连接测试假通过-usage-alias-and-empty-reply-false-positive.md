# LLM 用量键名与连接测试假通过（usage alias & empty-reply false positive）

> 沉淀日期：2026-11-03
> 来源项目：企业知识库 Agent（v1.19.5）
> 关键词：usage_metadata、input_tokens/output_tokens、连接测试、推理模型、finish_reason=length、假通过

---

## 1 两个真实缺陷

### 1.1 用量细分字段恒为 NULL

- **现象**：`message_usage` 表每轮问答都有记录，`total_tokens` 有值，但 `prompt_tokens/completion_tokens` 恒为 NULL；历史 DeepSeek 记录同样为空。
- **根因**：落库函数只读 OpenAI 原生键名 `prompt_tokens/completion_tokens`，而 LangChain 流式 `AIMessageChunk.usage_metadata` 上报的是 `input_tokens/output_tokens/total_tokens`。取不到键就写 NULL，不是 0，所以聚合时「有总量、无细分」。
- **判断口径**：这不是模型差异，而是**全项目写入口径缺陷**——只要走 LangChain 流式，所有模型都会中招。

### 1.2 连接测试「假通过」

- **现象**：推理型模型（`moonshotai/kimi-k3.1-pro`）调用连接测试返回 `{"ok": true, "reply": ""}`；HTTP 200、正文空、`finish_reason=length`。同端点 deepseek-chat 正常返回「连接成功」。
- **根因**：端点硬编码 `max_tokens=32, temperature=0`，且不校验 `reply` 直接返回 `ok: true`。推理模型先消耗 reasoning token，32 的预算全被吃掉，正文自然为空。HTTP 200 只代表网关可达，不代表模型产出了内容。
- **危险点**：把「token 预算耗尽」误报成「连接成功」，会让用户误以为配置可用，实际对话时却答不出东西。

---

## 2 修复方案（可复用）

### 2.1 用量键名归一放在唯一落库入口

```python
def _int(*keys):
    for key in keys:
        if usage and usage.get(key) is not None:
            return int(usage[key])
    return None

prompt = _int("prompt_tokens", "input_tokens")
completion = _int("completion_tokens", "output_tokens")
total = _int("total_tokens", "total")
if total is None and prompt is not None and completion is not None:
    total = prompt + completion
```

原则：

1. **在写入口归一，不在调用方分支**——`save_message_usage` 是全项目唯一写入口，改一处覆盖所有路由。
2. **NULL 语义保持不变**——上游未上报写 NULL，不伪造 0；只有 input/output 都齐时才按和补 total。
3. **历史数据不回溯**——旧记录没留存原始 usage，无法可靠回填；如实标注缺失，比编造数据安全。

### 2.2 连接测试：预算可配置 + 正文非空才算通过

```python
max_tokens = max(512, int(getattr(cfg, "model_test_max_tokens", 512) or 512))

def _result(ms, reply, finish_reason, used_base, hint=None):
    if not reply:
        raise HTTPException(502, (
            f"模型返回空正文（finish_reason={finish_reason or 'unknown'}，"
            f"max_tokens={max_tokens}）——连接可达但未产出内容，"
            "请提高 MODEL_TEST_MAX_TOKENS 或更换模型"
        ))
    return {"ok": True, "latency_ms": ms, "reply": reply,
            "finish_reason": finish_reason, "max_tokens": max_tokens, ...}
```

原则：

1. **正文校验放在异常归口之外**——若在 `try` 内抛 `HTTPException`，会被通用 `except Exception` 二次包装成「连接失败：502: ...」，错误原因被污染。
2. **预算双保险**——`load_config` 夹紧一次、端点入口再夹紧一次，防止配置文件/环境变量写入 32 后复发。
3. **响应回显诊断字段**——`finish_reason` + `max_tokens` 让排查能区分「连不上」和「连上但无正文」。
4. **默认配置不动**——修判定逻辑，不改用户已选默认模型；可选模型项保留。

---

## 3 验证清单

- 单测：usage 双键名落库、total 补齐、旧键兼容；
- API 集成：空正文 → 502；足额预算 + 非空正文 → 200 `ok=true`；小预算自动夹紧 512；
- 真实链路：同一推理模型在 512 预算下由「200 + 空正文」变为「200 + 正文『连接成功』」；对照组默认模型不回归；
- 全量回归：pytest 238/238；
- 运行方式：后端**不带 `--reload`** 启动验证，避免 WatchFiles 重载干扰任务宿主进程。

---

## 4 一句话结论

> HTTP 200 ≠ 连接可用；`total_tokens` 有值 ≠ 细分口径正确。凡是「上游上报 → 本地落库/判定」的链路，都要对齐**上游真实键名**和**内容非空**这两个边界。
