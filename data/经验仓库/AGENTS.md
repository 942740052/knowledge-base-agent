{
  "version": "1.0.0",
  "description": "个人开发经验沉淀与 AI Agent 协作基础设施 - 全局规则",
  "workspaceRoot": "E:\\经验仓库",

  "globalRules": {
    "naming": {
      "format": "中文-英文",
      "rule": "中文在前，英文在后，用连字符 `-` 连接",
      "examples": [
        "通用开发-task-dev",
        "需求对齐-requirement-alignment.md",
        "创建Agent-create-agent.ps1"
      ],
      "note": "所有文件和目录统一采用此格式"
    },

    "workspace": {
      "projectWorkspace": "基于通用库为当前项目搭建专属工作库",
      "generalWorkspace": "跨项目共享的经验库，沉淀可复用资产",
      "reusePolicy": "新任务中基于已有脚本/模板/经验文档继续开发，避免从零开始"
    },

    "taskStart": {
      "understandingThreshold": "95%",
      "rule": "主动向用户提问，确认理解达到 95% 后再开始执行",
      "antiPattern": "不急于动手，先对齐需求和预期"
    },

    "shortProject": {
      "rule": "开始前完成 TodoList（任务书），做好计划",
      "progressTracking": "每完成一个步骤做好标记，保持进度可见"
    },

    "longProject": {
      "rule": "制定长期计划，每个步骤都列好子计划",
      "execution": "所有回答和行动都基于计划推进，不偏离",
      "timeBuffer": "关键交付物（录屏/提交）提前到截止前2周以上，留足应急修改空间"
    },

    "scriptAssets": {
      "location": "03-脚本-scripts/",
      "classification": "按语言分类（js / py / shell）",
      "reusePolicy": "保留可复用的脚本作为经验资产，新任务基于已有脚本继续开发"
    },

    "textProcessing": {
      "corePrinciples": [
        "压缩抽象的文字，提炼核心结论",
        "对全文文档进行一致性校验，确保逻辑自洽"
      ],
      "structuredValidation": {
        "rule": "对文档结构进行规范性检查",
        "checks": ["标题层级", "段落逻辑", "格式统一性"]
      },
      "diffPerspective": {
        "rule": "以 diff 差异视角审视文档变更",
        "focus": "关注增删改的合理性，避免信息丢失或冗余"
      },
      "reviewAgent": {
        "rule": "以独立评审 Agent 角色对文档进行审查",
        "perspective": "从第三方视角发现盲点和问题",
        "outputFormat": "先列优点，再列问题，按严重程度排序（高/中/低）"
      }
    },

    "sopWorkflow": {
      "correctionPoints": {
        "rule": "在 SOP 流程中预设纠偏检查点",
        "action": "关键节点主动验证，防止方向跑偏"
      },
      "contextExpectation": {
        "rule": "在上下文阶段明确预期产出",
        "benefit": "提前对齐输出标准，减少返工"
      },
      "verifyCompressReview": {
        "verify": "确认产出符合预期",
        "compress": "精简冗余信息，提炼核心",
        "review": "最终把关，降低沟通和修改成本"
      }
    },

    "codeReview": {
      "architecture": {
        "rule": "每个步骤使用独立 Agent（子代理）处理",
        "flow": "子代理完成各自职责后，将结果返回给主 Agent"
      },
      "mainAgent": {
        "rule": "主 Agent 负责汇总、协调和最终决策",
        "focus": "不直接处理细节，专注于全局把控",
        "conflictResolution": "如果子 Agent 结果有冲突，标记出来并给出主 Agent 的判断"
      },
      "subAgents": ["评审Agent", "Diff审查Agent", "验证Agent"]
    },

    "jobHunting": {
      "methodology": {
        "stages": ["定位", "准备", "投递", "面试", "谈判", "决策"],
        "completionStandard": "每个阶段有明确的输入输出和完成标准"
      },
      "corePrinciples": {
        "alignment95": "明确目标岗位、公司类型、薪资期望后再行动（95%原则）",
        "planDriven": "用 TodoList / 进度追踪表管理投递和面试节奏",
        "dataDriven": "简历用 STAR + 量化成果，Offer对比用多维评分表",
        "assetReuse": "STAR故事库、面试问题库、简历模板持续迭代复用"
      },
      "agentCollaboration": {
        "orchestrator": {
          "agent": "求职编排Agent",
          "role": "统筹全流程、制定计划、追踪进度",
          "phase": "全程"
        },
        "resumeOptimizer": {
          "agent": "简历优化Agent",
          "role": "JD分析、简历诊断、ATS优化、Bullet重写",
          "phase": "准备期"
        },
        "interviewPrep": {
          "agent": "面试准备Agent",
          "role": "问题预测、STAR故事库、模拟面试、反问清单",
          "phase": "面试期"
        },
        "offerAnalyst": {
          "agent": "Offer分析Agent",
          "role": "薪酬拆解、市场对比、多维评分、谈判策略",
          "phase": "决策期"
        }
      }
    },

    "aiModelCompetition": {
      "trackSelection": {
        "methodology": "四维评估矩阵",
        "formula": "综合得分 = 团队匹配×35% + 学习价值×25% + (6-获奖难度)×20% + (6-技术难度)×20%",
        "priorities": ["痛点清晰度优先", "演示效果权重调高", "竞品密度要低"]
      },
      "architecture": {
        "pattern": "三钳流水线模式",
        "rule": "三段式流水线，对应真实工作流",
        "whyThree": "过少无编排故事，过多做不完"
      },
      "dataTransfer": {
        "format": "JSON + UTF-8编码",
        "schemaVersion": "每个输出必须带 schema_version 字段",
        "validation": "每个Skill内置Schema校验器，校验失败自动重试（最多3次）"
      },
      "exceptionHandling": {
        "principle": "宁可降级产出可用结果，不可整链崩溃无输出；每级降级在日志中留痕",
        "maxRetry": {
          "parseFail": 3,
          "noMatchResource": 2,
          "generationTimeout": 2
        }
      },
      "complianceFirst": "先确认硬性约束（人数/时间/平台/格式），再设计方案",
      "demoPriority": "比赛评审时间有限，3-5分钟录屏必须直观震撼",
      "differentiationOverPerfection": "差异化比完美更重要，评委看的是创新不是复刻",
      "degradationDesign": "宁可产出部分结果，不可整链崩溃；每级留痕可追溯",
      "simulatedData": "不依赖外部真实数据，自造多套测试集"
    }
  },

  "repositoryStructure": {
    "root": "E:\\经验仓库",
    "layout": {
      "README.md": "仓库总览",
      "开发提示词经验总结文档.md": "核心经验总结（Markdown版）",
      "开发提示词经验总结文档.txt": "核心经验总结（纯文本版）",
      "索引-index.md": "自动生成的全仓索引",
      "01-文档-docs/": "静态经验文档（按类别子目录）",
      "02-Agents-agents/": "Agent 角色定义",
      "03-脚本-scripts/": "可复用脚本资产（js/py/shell）",
      "04-模板-templates/": "文档模板",
      "05-工具-tools/": "自动化工具"
    },
    "documentCategories": [
      "通用开发-task-dev",
      "文本处理-text-processing",
      "SOP工作流-sop-workflow",
      "CodeReview-code-review",
      "求职-job-hunting",
      "AI大模型竞赛-ai-model-competition"
    ]
  },

  "agentDefinitions": {
    "orchestratorPattern": {
      "rule": "编排Agent不直接处理细节，专注于全局把控",
      "responsibilities": ["拆解任务", "分发子任务", "收集结果", "汇总分析", "最终决策"]
    },
    "subAgentPattern": {
      "rule": "子Agent完成各自职责后，将结果返回给主Agent",
      "independence": "子Agent之间不互相调用，统一由主Agent协调"
    },
    "availableAgents": {
      "codeReview": {
        "orchestrator": "CodeReview编排Agent",
        "subAgents": ["评审Agent", "Diff审查Agent", "验证Agent"]
      },
      "jobHunting": {
        "orchestrator": "求职编排Agent",
        "subAgents": ["简历优化Agent", "面试准备Agent", "Offer分析Agent"]
      }
    }
  },

  "templates": {
    "experience": "04-模板-templates/经验文档-模板-experience-template.md",
    "agent": "04-模板-templates/Agent定义-模板-agent-definition-template.md",
    "longProjectPlan": "04-模板-templates/长项目计划-模板-long-project-plan-template.md",
    "projectTodoList": "04-模板-templates/项目TodoList-模板-project-todolist-template.md",
    "resume": "04-模板-templates/简历模板-resume-template.md",
    "interviewChecklist": "04-模板-templates/面试准备Checklist模板-interview-checklist-template.md",
    "offerComparison": "04-模板-templates/Offer对比分析表模板-offer-comparison-template.md",
    "jobTracking": "04-模板-templates/求职进度追踪表模板-job-tracking-template.md"
  },

  "tools": {
    "createExperience": {
      "path": "05-工具-tools/创建经验文档-create-experience.ps1",
      "usage": ".\\05-工具-tools\\创建经验文档-create-experience.ps1 -Category \"通用开发\" -Name \"新经验名称\"",
      "categories": ["通用开发", "文本处理", "SOP工作流", "CodeReview", "求职", "AI大模型竞赛"]
    },
    "createAgent": {
      "path": "05-工具-tools/创建Agent-create-agent.ps1",
      "usage": ".\\05-工具-tools\\创建Agent-create-agent.ps1 -Name \"Agent名称\" -Type \"评审\"",
      "types": ["评审", "审查", "验证", "编排", "其他"]
    },
    "rebuildIndex": {
      "path": "05-工具-tools/重建索引-rebuild-index.ps1",
      "usage": ".\\05-工具-tools\\重建索引-rebuild-index.ps1",
      "trigger": "每次添加/修改/删除文档后运行"
    }
  },

  "taskFramework": {
    "target": "目标:我想完成什么",
    "background": "背景：这件事为什么重要",
    "materials": "素材：相关文档的路径",
    "constraints": "限制：哪些不能触碰",
    "acceptance": "验收：怎样验收？",
    "repeatTask": "复述任务",
    "distinguishFacts": "区分事实",
    "note": "AI留下的不止一个答案"
  }
}
