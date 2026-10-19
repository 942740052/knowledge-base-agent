"""离线自检假实现（FR-038 离线自检模式）。

职责：断网 / 无 API 密钥时，以「假 embedding + 假对话模型」跑通全链路，
不依赖任何外部 API。详细设计说明书 §4：离线模式下 embed_model 项替换为
内置哈希向量器，其余参数不变，保证评测口径一致。

两个组件：
- HashEmbeddings：文本 → 确定性 1024 维向量（字符 2-gram 符号哈希）。
  特性：两段文本共享的字符片段越多，余弦相似度越高。因此离线评测中
  「与文档措辞接近的问题」能真实命中、「无关问题」会真实触发拒答，
  检索→拒答链路的验证结论对联机模式有效。
- OfflineChatModel：模板式假对话模型，实现标准 stream 接口，
  从提示词中提取资料块，产出带引用编号 [1] 的模板回答（模拟流式）。
"""

import hashlib
import math
import re

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult


class HashEmbeddings:
    """哈希向量器（假 embedding，FR-038）。

    与真 embedding（bge-m3，1024 维）维度一致；同样文本永远得到同样向量
    （确定性），不同文本的相关性由共享 2-gram 数量决定。
    实现了 langchain 的 Embeddings 接口（embed_documents / embed_query）。
    """

    def __init__(self, dim: int = 1024):
        self.dim = dim

    def _embed_one(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        # 字符 2-gram 列表（单个字符文本退化为自身）
        tokens = [text[i : i + 2] for i in range(max(len(text) - 1, 0))] or ([text] if text else [])
        for tok in tokens:
            digest = hashlib.md5(tok.encode("utf-8")).hexdigest()
            idx = int(digest[:8], 16) % self.dim       # 哈希 → 维度槽位
            sign = 1.0 if int(digest[8:16], 16) & 1 == 0 else -1.0  # 符号打散
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]  # L2 归一化 → 余弦空间

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed_one(text)


class OfflineChatModel(BaseChatModel):
    """模板式假对话模型（FR-038）。

    不发任何网络请求。从最后一条 human 消息中解析【参考资料】块，
    有资料 → 产出带 [1] 引用的摘录式回答；无资料（闲聊）→ 闲聊模板。
    每次按 6 字符一块 yield，模拟真实流式节奏（FR-011 链路验证）。
    """

    _REF_MARK = re.compile(r"【参考资料】(.*?)【问题】", re.S)  # 全角括号（与 qa.prompt 一致）
    _SNIPPET = re.compile(r"\[(\d+)\]\s*(.+)")

    @property
    def _llm_type(self) -> str:
        return "offline-chat-model"

    def _render(self, messages: list[BaseMessage]) -> str:
        last_human = next(
            (m.content for m in reversed(messages) if m.type == "human"), ""
        )
        if isinstance(last_human, list):
            last_human = "".join(str(p) for p in last_human)
        ref_match = self._REF_MARK.search(last_human)
        if ref_match:
            snippets = self._SNIPPET.findall(ref_match.group(1))
            if snippets:
                no, text = snippets[0]
                excerpt = text.strip()[:80]
                return (
                    f"【离线自检模式】根据知识库资料 [{no}] 作答（原文摘录）："
                    f"{excerpt}……\n说明：当前为离线自检（FR-038），未调用外部模型；"
                    "联机后将由 deepseek-chat 基于以上资料生成完整回答。[1]"
                )
        return (
            "【离线自检模式】你好！我是企业知识库智能问答助手。"
            "当前处于离线自检（FR-038），未调用外部模型。"
            "联机后可直接提问企业知识库相关问题，闲聊也会由模型正常回应。"
        )

    def _stream(self, messages, stop=None, run_manager=None, **kwargs):
        text = self._render(list(messages))
        for i in range(0, len(text), 6):  # 分块产出，模拟流式
            chunk = ChatGenerationChunk(
                message=AIMessageChunk(content=text[i : i + 6])
            )
            if run_manager:
                run_manager.on_llm_new_token(chunk.text, chunk=chunk.message)
            yield chunk

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        text = self._render(list(messages))
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=text))])
