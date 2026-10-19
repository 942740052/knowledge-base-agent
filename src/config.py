"""配置管理（FR-034 密钥管理 / FR-035 配置管理）。

职责：集中管理模型名、API 密钥、base_url、chunk 参数、topK、拒答阈值等。
说明：API 密钥从环境变量读取，不落库明文。

TODO（第三阶段实现）：
- 从环境变量读取 DEEPSEEK_API_KEY / SILICONFLOW_API_KEY
- 暴露统一的 config 对象（模型/向量/检索/拒答参数）
"""
