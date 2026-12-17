<template>
  <!-- 问答 v1.6：与设计稿 page-chat-welcome / page-chat-thread 双态同源
       会话列表已上移至应用壳侧栏，本页为全宽单栏；欢迎态居中 720px 大输入卡，对话态 860px 消息流 -->
  <div class="pgt-root">
    <!-- ============ 欢迎态：无消息且未流式 ============ -->
    <div v-if="!messages.length && !streaming && !composeLocked" class="pgt-welcome-zone">
      <div class="pgt-welcome">
        <div class="pw-badge" aria-hidden="true"><AppIcon :name="selectedAgent?.icon || 'library'" :size="18" /></div>
        <h1 class="pw-title">{{ heroTitle }}</h1>
        <p class="pw-sub">{{ heroSub }}</p>

        <div class="pw-input-card">
          <!-- @ 限定文档 chips（v1.8 StageC）：发送即清空，单发生效 -->
          <div v-if="mentionDocs.length" class="mention-chips">
            <span v-for="d in mentionDocs" :key="d.source" class="mention-chip">
              <AppIcon name="file-text" :size="11" />
              <span class="mc-name">{{ d.name }}</span>
              <button type="button" class="mc-x" @click="removeMention(d.source)">×</button>
            </span>
          </div>
          <!-- v1.18 已限定知识库（随会话持续，@ 弹层可调） -->
          <div v-if="selectedKbIds.size" class="mention-chips">
            <span class="mention-chip is-kb">
              <AppIcon name="library" :size="11" />
              <span class="mc-name">已限定 {{ selectedKbIds.size }} 个知识库</span>
              <button type="button" class="mc-x" title="取消库限定" @click="clearKbs()">×</button>
            </span>
          </div>
          <!-- 附件 chips（v1.8 StageD）：发送即清空，单发生效 -->
          <div v-if="attachFiles.length" class="mention-chips">
            <span v-for="a in attachFiles" :key="a.id" class="mention-chip is-attach">
              <AppIcon name="paperclip" :size="11" />
              <span class="mc-name">{{ a.name }}</span>
              <button type="button" class="mc-x" title="移除附件" @click="removeAttach(a.id)">×</button>
            </span>
          </div>
          <p v-if="requestNotice" class="pgt-request-notice" role="status">{{ requestNotice }}</p>
          <textarea
            v-model="input" rows="2" class="pw-field"
            placeholder="向知识库提问…（输入 @ 限定检索范围）" :disabled="streaming"
            @keydown="onInputKey"
          ></textarea>
          <div class="pw-toolbar">
            <button type="button" class="pw-agent" title="选择智能体" @click="toggleAgentPop">
              <AppIcon name="bot" :size="12" />
              <span>{{ agentLabel }}</span>
            </button>
            <button type="button" class="pw-model" title="切换对话模型" @click="toggleModelPop">
              <AppIcon name="zap" :size="12" />
              <span>{{ modelLabel }}</span>
            </button>
            <button
              type="button" class="pw-param" :class="{ 'is-dirty': paramsDirty }"
              title="检索参数（本次会话生效）" @click="toggleParamPop"
            >
              <AppIcon name="sliders-horizontal" :size="12" />
              <span>参数</span>
            </button>
            <button
              type="button" class="pw-mention" title="@ 限定知识库检索范围"
              @click="toggleMentionPop($event)"
            >@</button>
            <button
              v-if="!demo"
              type="button" class="pw-attach" :class="{ 'is-off': attachDisabled }"
              :title="attachDisabled ? '该智能体未开启附件上传' : '上传附件（.md/.txt/.pdf/.docx）'"
              @click="onAttach"
            >
              <AppIcon name="paperclip" :size="14" />
            </button>
            <button
              type="button" class="pw-send" :class="{ 'is-stop': streaming }" :aria-label="streaming ? '停止生成' : '发送'"
              :disabled="!input.trim() && !streaming"
              @click="streaming ? stop() : send()"
            >
              <AppIcon :name="streaming ? 'square' : 'arrow-up'" :size="14" />
            </button>
          </div>
        </div>

        <div class="pw-chips">
          <button v-for="q in welcomeQuestions" :key="q" type="button" class="pw-chip" @click="ask(q)">
            {{ q }}
          </button>
        </div>
      </div>
    </div>

    <!-- ============ 对话态：消息流 ============ -->
    <template v-else>
      <div ref="flowEl" class="pgt-thread-zone" @scroll="onThreadScroll">
        <div class="pgt-flow" @click="onFlowClick">
          <div v-if="historyLoading" class="pgt-history-status" role="status">正在加载会话记录…</div>
          <div v-else-if="historyError" class="pgt-history-status">
            <span role="status">{{ historyError }}</span>
            <el-button @click="loadHistory(threadId)">重试加载</el-button>
            <el-button @click="startNewChat">新建会话</el-button>
          </div>
          <template v-for="(m, i) in messages" :key="i">
            <div v-if="m.role === 'user'" :id="`q-${i}`" class="msg-user">{{ m.content }}</div>
            <div v-else class="msg-ai" :data-mi="i">
              <div class="ma-ans" v-html="m.html"></div>
              <div v-if="m.mentions" class="ma-limited" title="本次回答仅在所选文档范围内检索">
                <AppIcon name="at-sign" :size="11" />
                已限定 {{ m.mentions }} 篇文档
              </div>
              <!-- v1.9.1 / v1.38.0：回答来源标识——四类一眼可辨，零引用不冒充知识库依据 -->
              <div v-if="m.badge" class="ma-source" :class="'is-' + m.badge.tone">
                <AppIcon :name="m.badge.icon" :size="11" />
                {{ m.badge.label }}
              </div>
              <!-- v1.18.2 引用区（对齐 WeKnora：汇总行折叠 + 文档卡可展开片段原文） -->
              <div v-if="m.citations?.length" class="ma-refs">
                <button
                  type="button" class="mar-summary"
                  :aria-expanded="openRefs.has(i)"
                  @click="toggleRefs(i)"
                >
                  <AppIcon name="quote" :size="12" class="mar-sum-ic" />
                  引用了 {{ m.citations.length }} 个相关资料
                  <AppIcon
                    name="chevron-down" :size="12" class="mar-sum-arrow"
                    :class="{ 'is-open': openRefs.has(i) }"
                  />
                </button>
                <template v-if="openRefs.has(i)">
                  <div class="mar-proc">
                    找到 {{ m.citations.length }} 条引用，来自 {{ groupCites(m.citations).length }} 个来源
                  </div>
                  <div class="mar-head">参考来源</div>
                  <div v-for="g in groupCites(m.citations)" :key="g.key" class="ma-ref">
                    <button
                      type="button" class="mar-doc-row"
                      :aria-expanded="openRefDocs.has(`${i}:${g.key}`)"
                      @click="toggleRefDoc(i, g.key)"
                    >
                      <span class="mar-doc-ic">
                        <AppIcon :name="g.kind === 'web' ? 'globe' : 'file-text'" :size="13" />
                      </span>
                      <span class="mar-file">{{ g.file }}</span>
                      <span v-if="g.kind === 'web'" class="mar-kind">网页</span>
                      <span v-if="g.attachment" class="mar-att">用户附件</span>
                      <span class="mar-count">{{ g.items.length }} 条</span>
                      <AppIcon
                        name="chevron-down" :size="13" class="mar-sum-arrow"
                        :class="{ 'is-open': openRefDocs.has(`${i}:${g.key}`) }"
                      />
                    </button>
                    <div v-if="openRefDocs.has(`${i}:${g.key}`)" class="mar-chunks">
                      <div v-for="c in g.items" :key="c.no" class="mar-chunk">
                        <button
                          type="button" class="mar-sec"
                          :class="{ 'is-web': g.kind === 'web' }"
                          :data-no="c.no" :data-href="c.href" :title="g.kind === 'web' ? c.href : c.section"
                        ><span class="mar-no">{{ c.no }}</span><span class="mar-sec-t">{{ c.section || (g.kind === 'web' ? c.href : '未命名节') }}</span><span
                          v-if="c.score != null" class="mar-score"
                          :class="c.score >= 0.8 ? 'is-high' : c.score >= 0.5 ? 'is-mid' : 'is-low'"
                        >{{ (c.score * 100).toFixed(1) }}%</span><span
                          v-if="g.kind === 'web'" class="mar-ext">打开</span></button>
                        <template v-if="g.kind === 'web'">
                          <p class="mar-chunk-text mar-web-url">{{ c.href }}</p>
                        </template>
                        <template v-else-if="chunkTexts[`${i}:${c.no}`]?.text">
                          <p class="mar-chunk-text" :class="{ 'is-folded': !openChunkText.has(`${i}:${c.no}`) }">
                            {{ chunkTexts[`${i}:${c.no}`]?.text }}
                          </p>
                          <button
                            v-if="(chunkTexts[`${i}:${c.no}`]?.chars || 0) > 160"
                            type="button" class="mar-chunk-toggle"
                            @click="toggleChunkText(`${i}:${c.no}`)"
                          >{{ openChunkText.has(`${i}:${c.no}`) ? '收起原文' : '展开原文' }}</button>
                        </template>
                        <div v-else-if="chunkTexts[`${i}:${c.no}`]?.err" class="mar-chunk-err">
                          {{ chunkTexts[`${i}:${c.no}`]?.err }}
                        </div>
                        <div v-else class="mar-chunk-loading">加载片段原文…</div>
                      </div>
                    </div>
                  </div>
                </template>
              </div>
              <!-- v1.18.1 消息操作条（对齐 WeKnora：复制 / 反馈 / 从这里分叉）
                   demo 无 sessions 接口 → 反馈与分叉不渲染 -->
              <div v-if="!streaming" class="ma-actions">
                <button type="button" class="ma-regen" title="复制回答" @click="copyAnswer(m)">
                  <AppIcon name="quote" :size="12" /> 复制
                </button>
                <button
                  v-if="!demo"
                  type="button" class="ma-regen" :class="{ 'is-on': m.feedback === 1 }"
                  title="有用" @click="sendFeedback(m, 1)"
                >👍</button>
                <button
                  v-if="!demo"
                  type="button" class="ma-regen" :class="{ 'is-on': m.feedback === -1 }"
                  title="内容有误" @click="sendFeedback(m, -1)"
                >👎</button>
                <button
                  v-if="!demo"
                  type="button" class="ma-regen" title="从这条回答继续分叉新会话"
                  @click="forkFromMessage(i)"
                >
                  <AppIcon name="git-branch" :size="12" /> 从这里分叉
                </button>
                <button v-if="i === messages.length - 1 && m.question" type="button" class="ma-regen" @click="ask(m.question)">
                  <AppIcon name="history" :size="12" />
                  再次提问
                </button>
              </div>
              <!-- v1.12 追问推荐（SSE suggest 事件，点击即问） -->
              <div
                v-if="i === messages.length - 1 && suggestChips.length && !streaming"
                class="ma-suggest"
              >
                <AppIcon name="sparkles" :size="12" class="ma-suggest-ic" />
                <button
                  v-for="q in suggestChips" :key="q" type="button"
                  class="ma-suggest-chip" @click="ask(q)"
                >{{ q }}</button>
              </div>
            </div>
          </template>

          <div v-if="streaming" class="msg-ai">
            <!-- v1.19.4 思考过程面板：竖排步骤 + 真实中间结果（改写词/命中片段），
                 首 token 到达后收起为一行摘要，随后回答流式打印 -->
            <div class="think" :class="{ 'is-done': !!streamHtml }">
              <div class="think-head">
                <AppIcon name="sparkles" :size="13" class="think-ic" :class="{ spin: !streamHtml }" />
                <span class="think-label">{{ streamHtml ? '正在输出回答' : '正在处理问题' }}</span>
              </div>
              <div v-if="!streamHtml" class="think-steps">
                <div
                  v-for="s in STAGE_STEPS" :key="s.key"
                  class="think-step" :class="'is-' + stageState(s.key)"
                >
                  <span class="think-mark">
                    <AppIcon v-if="stageState(s.key) === 'done'" name="check" :size="11" />
                    <span v-else class="think-dot"></span>
                  </span>
                  <span class="think-t">{{ s.label }}</span>
                  <span v-if="stageDetails[s.key]" class="think-d">{{ stageDetails[s.key] }}</span>
                </div>
              </div>
              <div v-else class="think-sum">
                <span v-for="s in STAGE_STEPS.filter((step) => stages[step.key] === 'done')" :key="s.key" class="think-sum-i">
                  <AppIcon name="check" :size="10" />
                  {{ s.label }}<template v-if="stageDetails[s.key]"> · {{ stageDetails[s.key] }}</template>
                </span>
              </div>
            </div>
            <div v-if="streamHtml" class="ma-ans" v-html="streamHtml"></div>
            <div v-else class="ma-skeleton">
              <span class="sk-bar" style="width: 82%"></span>
              <span class="sk-bar" style="width: 95%"></span>
              <span class="sk-bar" style="width: 60%"></span>
            </div>
            <div class="ma-stream-foot">生成中…</div>
          </div>
        </div>
      </div>

      <!-- 对话态底部输入区（吸底） -->
      <div class="pgt-input-zone">
        <button v-if="!followLatest && messages.length" type="button" class="pgt-latest" @click="goToLatest">回到最新消息</button>
        <div class="pgt-input-card">
          <!-- @ 限定文档 chips（v1.8 StageC）：发送即清空，单发生效 -->
          <div v-if="mentionDocs.length" class="mention-chips">
            <span v-for="d in mentionDocs" :key="d.source" class="mention-chip">
              <AppIcon name="file-text" :size="11" />
              <span class="mc-name">{{ d.name }}</span>
              <button type="button" class="mc-x" @click="removeMention(d.source)">×</button>
            </span>
          </div>
          <!-- v1.18 已限定知识库（随会话持续，@ 弹层可调） -->
          <div v-if="selectedKbIds.size" class="mention-chips">
            <span class="mention-chip is-kb">
              <AppIcon name="library" :size="11" />
              <span class="mc-name">已限定 {{ selectedKbIds.size }} 个知识库</span>
              <button type="button" class="mc-x" title="取消库限定" @click="clearKbs()">×</button>
            </span>
          </div>
          <!-- 附件 chips（v1.8 StageD）：发送即清空，单发生效 -->
          <div v-if="attachFiles.length" class="mention-chips">
            <span v-for="a in attachFiles" :key="a.id" class="mention-chip is-attach">
              <AppIcon name="paperclip" :size="11" />
              <span class="mc-name">{{ a.name }}</span>
              <button type="button" class="mc-x" title="移除附件" @click="removeAttach(a.id)">×</button>
            </span>
          </div>
          <p v-if="requestNotice" class="pgt-request-notice" role="status">{{ requestNotice }}</p>
          <textarea
            v-model="input" rows="1" class="pgt-field"
            placeholder="向知识库提问…（输入 @ 限定检索范围）" :disabled="streaming || composeLocked"
            @keydown="onInputKey"
          ></textarea>
          <div class="pgt-toolbar">
            <button type="button" class="pgt-agent" title="选择智能体" @click="toggleAgentPop">
              <AppIcon name="bot" :size="12" />
              <span>{{ agentLabel }}</span>
            </button>
            <button type="button" class="pgt-model" title="切换对话模型" @click="toggleModelPop">
              <AppIcon name="zap" :size="12" />
              <span>{{ modelLabel }}</span>
            </button>
            <button
              type="button" class="pgt-param" :class="{ 'is-dirty': paramsDirty }"
              title="检索参数（本次会话生效）" @click="toggleParamPop"
            >
              <AppIcon name="sliders-horizontal" :size="12" />
              <span>参数</span>
            </button>
            <button
              type="button" class="pgt-mention" title="@ 限定知识库检索范围"
              @click="toggleMentionPop($event)"
            >@</button>
            <button
              v-if="!demo"
              type="button" class="pgt-attach" :class="{ 'is-off': attachDisabled }"
              :title="attachDisabled ? '该智能体未开启附件上传' : '上传附件（.md/.txt/.pdf/.docx）'"
              @click="onAttach"
            >
              <AppIcon name="paperclip" :size="14" />
            </button>
            <button
              type="button" class="pgt-send" :class="{ 'is-stop': streaming }" :aria-label="streaming ? '停止生成' : '发送'"
              :disabled="composeLocked || (!input.trim() && !streaming)"
              @click="streaming ? stop() : send()"
            >
              <AppIcon :name="streaming ? 'square' : 'arrow-up'" :size="14" />
            </button>
          </div>
        </div>
        <div class="pgt-hint">Enter 发送 · Shift+Enter 换行</div>
      </div>

      <!-- 问题大纲锚点条（v1.7）：多轮提问时点击滚动到对应消息 -->
      <div v-if="outline.length >= 2" class="pgt-outline">
        <button
          v-for="o in outline" :key="o.i" type="button"
          class="ol-item" :title="o.text" @click="scrollToQ(o.i)"
        >
          <span class="ol-dot"></span>
          <span class="ol-tx">{{ o.text }}</span>
        </button>
      </div>
    </template>

    <!-- 引用切片预览浮层（v1.7）：正文角标 / 来源卡片段芯片点击弹出 -->
    <Teleport to="body">
      <div
        v-if="chunkPop" class="chunk-pop"
        :style="{ left: chunkPop.x + 'px', top: chunkPop.y + 'px' }"
      >
        <div class="cp-head">
          <AppIcon name="file-text" :size="13" />
          <span class="cp-file">{{ fileName(chunkPop.cite.source) }}</span>
          <span v-if="chunkPop.cite.section" class="cp-sec">{{ chunkPop.cite.section }}</span>
          <button type="button" class="cp-close" title="关闭" @click="chunkPop = null">×</button>
        </div>
        <div class="cp-body">
          <div v-if="chunkPop.loading" class="cp-note">加载切片原文…</div>
          <div v-else-if="chunkPop.error" class="cp-note is-err">{{ chunkPop.error }}</div>
          <template v-else>{{ chunkPop.data?.content }}</template>
        </div>
        <div class="cp-foot">
          <template v-if="chunkPop.data">切片 #{{ chunkPop.data.chunk_index + 1 }}</template>
          <template v-else>引用 [{{ chunkPop.cite.no }}]</template>
        </div>
      </div>
    </Teleport>

    <!-- 模型选择弹层（v1.8）：内置默认 + 第三方模型配置列表，选择持久化 -->
    <Teleport to="body">
      <div
        v-if="modelPop" class="model-pop is-up mp-fixed"
        :style="{ left: modelPop.x + 'px', top: modelPop.y + 'px' }"
      >
        <div class="mp-head">选择对话模型</div>
        <!-- v1.47.0 需求1：「添加模型」入口移出滚动列表，固定渲染在所有模型
             列表项下方的独立 div 容器（mp-foot）——列表滚动时该区域位置固定 -->
        <div class="mp-list mp-scroll">
          <button
            type="button" class="mp-item" :class="{ on: !modelId }"
            @click="pickModel(null)"
          >
            <AppIcon name="zap" :size="13" class="mp-ic" />
            <span class="mp-name">默认（内置）</span>
            <span class="mp-meta">{{ builtinMeta }}</span>
            <AppIcon v-if="!modelId" name="check" :size="13" class="mp-check" />
          </button>
          <button
            v-for="c in modelConfigs" :key="c.id" type="button"
            class="mp-item" :class="{ on: modelId === String(c.id) }"
            @click="pickModel(c)"
          >
            <AppIcon name="cpu" :size="13" class="mp-ic" />
            <span class="mp-name">{{ c.name }}</span>
            <span class="mp-meta">{{ c.model_name }}</span>
            <AppIcon v-if="modelId === String(c.id)" name="check" :size="13" class="mp-check" />
          </button>
          <!-- v1.44.0：空态整块可点 → 直接打开快速添加弹窗（不强制跳模型管理页） -->
          <div
            v-if="!modelConfigs.length && demo" class="mp-empty"
          >
            暂无第三方模型配置
          </div>
          <div
            v-else-if="!modelConfigs.length" class="mp-empty mp-empty-act"
            @click="openQuickAdd"
          >
            暂无第三方配置，点此快速添加
          </div>
        </div>
        <!-- v1.47.0：列表下方固定 footer（不随列表滚动），承载「添加模型」入口 -->
        <div v-if="!demo" class="mp-foot">
          <button type="button" class="mp-manage mp-add" @click="openQuickAdd">
            <AppIcon name="plus" :size="12" />
            添加模型
          </button>
        </div>
      </div>
    </Teleport>

    <!-- v1.44.0：快速添加模型弹窗（服务商预设 + 自定义表单 + 连通性测试） -->
    <ModelQuickAddDialog
      :visible="quickAddOpen"
      @close="quickAddOpen = false"
      @saved="onQuickSaved"
    />

    <!-- 智能体选择弹层（v1.8 StageB）：内置 + 自定义列表 + 管理入口，选择持久化 -->
    <Teleport to="body">
      <div
        v-if="agentPop" class="model-pop is-up mp-scroll"
        :style="{ left: agentPop.x + 'px', top: agentPop.y + 'px' }"
      >
        <div class="mp-head">选择智能体</div>
        <button
          type="button" class="mp-item" :class="{ on: !agentId }"
          title="不指定智能体：先检索知识库，未命中自动联网搜索"
          @click="pickAgent(null)"
        >
          <AppIcon name="message-square" :size="13" class="mp-ic" />
          <span class="mp-name">默认</span>
          <span class="mp-meta">先库后网</span>
          <AppIcon v-if="!agentId" name="check" :size="13" class="mp-check" />
        </button>
        <button
          v-for="a in agents" :key="a.id" type="button"
          class="mp-item" :class="{ on: agentId === String(a.id) }"
          :title="a.description" @click="pickAgent(a)"
        >
          <AppIcon :name="a.icon" :size="13" class="mp-ic" />
          <span class="mp-name">{{ a.name }}</span>
          <span v-if="a.is_builtin" class="mp-meta">内置</span>
          <AppIcon v-if="agentId === String(a.id)" name="check" :size="13" class="mp-check" />
        </button>
        <div v-if="!agents.length" class="mp-empty">
          智能体加载中或暂无——可到「智能体」页查看
        </div>
        <RouterLink v-if="!demo" to="/agents" class="mp-manage" @click="agentPop = null">
          <AppIcon name="settings" :size="12" />
          管理智能体
        </RouterLink>
      </div>
    </Teleport>

    <!-- @ 限定文档弹层（v1.8 StageC）：搜索 + 多选（点击即勾选），与可见性/智能体绑定取交集 -->
    <Teleport to="body">
      <div
        v-if="mentionPop" class="model-pop mention-pop"
        :style="{ left: mentionPop.x + 'px', top: mentionPop.y + 'px' }"
      >
        <div class="mp-head">限定检索范围（可多选）</div>
        <!-- v1.18 按知识库选择（chat kb_ids；全不选 = 全部启用库） -->
        <div v-if="kbOptions.length" class="mn-kb-row">
          <span class="mn-kb-label">知识库</span>
          <button
            v-for="kb in kbOptions" :key="kb.id" type="button"
            class="mn-kb-chip" :class="{ on: selectedKbIds.has(kb.id) }"
            @click="toggleKb(kb.id)"
          >{{ kb.name }}</button>
        </div>
        <input
          v-model="mentionQuery" class="mn-search" placeholder="搜索文档…"
          @keydown.enter.prevent
        />
        <div v-if="selectedAgent?.bindings?.length" class="mn-hint">
          当前智能体「{{ selectedAgent.name }}」已绑定 {{ selectedAgent.bindings.length }} 篇文档，@ 选择将与其取交集
        </div>
        <div class="mn-list">
          <button
            v-for="d in filteredMentionDocs" :key="d.source" type="button"
            class="mp-item" :class="{ on: isMentioned(d.source) }"
            :title="d.source" @click="toggleMention(d)"
          >
            <AppIcon name="file-text" :size="13" class="mp-ic" />
            <span class="mp-name">{{ d.name }}</span>
            <AppIcon v-if="isMentioned(d.source)" name="check" :size="13" class="mp-check" />
          </button>
          <div v-if="!filteredMentionDocs.length" class="mp-empty">
            {{ mentionDocsAll.length ? '无匹配文档' : '暂无已入库文档，先到「知识库」上传' }}
          </div>
        </div>
        <div class="mn-foot">
          <span>已选 {{ mentionDocs.length }} 篇</span>
          <button type="button" class="mn-done" @click="mentionPop = null">完成</button>
        </div>
      </div>
    </Teleport>

    <!-- 检索参数面板（v1.9）：默认值与范围由 /retrieval/defaults 同源下发，
         改动持久化到 localStorage，仅随本机会话请求生效 -->
    <Teleport to="body">
      <div
        v-if="paramPop" class="model-pop param-pop is-up"
        :style="{ left: paramPop.x + 'px', top: paramPop.y + 'px' }"
      >
        <div class="pp-head">
          <span>检索参数</span>
          <button
            type="button" class="pp-reset" :disabled="!paramsDirty"
            title="恢复服务端默认值" @click="resetParams"
          >恢复默认</button>
        </div>
        <div class="pp-body">
          <div class="pp-row">
            <div class="pp-label">
              <span>检索模式</span>
              <span class="pp-val">{{ params?.retrieval_mode === 'vector' ? '纯向量' : '混合检索' }}</span>
            </div>
            <div class="pp-seg" :class="{ 'is-locked': modeLocked }">
              <button
                type="button" :class="{ on: params?.retrieval_mode === 'hybrid' }"
                :disabled="modeLocked" @click="setMode('hybrid')"
              >混合</button>
              <button
                type="button" :class="{ on: params?.retrieval_mode === 'vector' }"
                :disabled="modeLocked" @click="setMode('vector')"
              >向量</button>
            </div>
            <p v-if="modeLocked" class="pp-hint">离线模式固定为纯向量检索</p>
          </div>

          <div class="pp-row" v-for="s in PARAM_SLIDERS" :key="s.key">
            <div class="pp-label">
              <span>{{ s.label }}</span>
              <span class="pp-val">{{ fmtParam(s.key) }}</span>
            </div>
            <input
              class="pp-range" type="range"
              :min="ranges[s.key]?.[0] ?? s.min" :max="ranges[s.key]?.[1] ?? s.max"
              :step="s.step" :value="params?.[s.key]" @input="onParamInput(s.key, $event)"
            >
            <p class="pp-hint">{{ s.hint }}</p>
          </div>
        </div>
        <div class="pp-foot">参数随每次提问下发，不修改服务端配置</div>
      </div>
    </Teleport>

    <!-- 附件选择（v1.8 StageD）：隐藏 file input，欢迎态 / 对话态两个回形针按钮共用 -->
    <input
      ref="attachInput" type="file" class="attach-input"
      accept=".md,.txt,.pdf,.docx" multiple @change="onAttachChange"
    >
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import api from '../api/client'
import { isDemoHost } from '../api/demo'
import AppIcon from '../components/AppIcon.vue'
import ModelQuickAddDialog from '../components/ModelQuickAddDialog.vue'
import { chatStream, fetchRetrievalDefaults, uploadChatAttachment, type Citation, type ChunkInfo, type FinalEvent } from '../api/chat'
import { maskSecrets } from '../utils/secrets'

interface Msg {
  role: 'user' | 'assistant'
  content: string
  html?: string
  citations?: Citation[]
  route?: string
  badge?: SourceBadge | null  // v1.38.0：来源徽标（实时与历史回放同一口径）
  mentions?: number   // v1.8 StageC：发送时 @ 限定文档数（回答带「已限定」徽标）
  question?: string   // v1.18.1：AI 消息对应的问题（反馈定位）
  feedback?: number   // v1.18.1：👍1 / 👎-1 / 未评 undefined
}

const route = useRoute()
const router = useRouter()
// 演示环境（demo.*）：后端只注册只读路由——附件之外的写入口（反馈/分叉/
// 添加模型/产物页/会话历史）一律隐藏或跳过请求，避免 404 报错弹窗
const demo = isDemoHost
const messages = ref<Msg[]>([])
const threadId = ref('')
const suggestChips = ref<string[]>([])  // v1.12 追问推荐（仅最后一轮展示）
const input = ref('')
// v1.19.3：会话独立草稿——每个会话未发送的输入各自保存，切换互不串台；
// sessionStorage 兜底（组件重挂载/刷新后仍在），发送成功即清除对应草稿
const DRAFTS_KEY = 'zhiku_drafts'
const drafts: Record<string, string> = (() => {
  try { return JSON.parse(sessionStorage.getItem(DRAFTS_KEY) || '{}') } catch { return {} }
})()
let draftThread = '' // 草稿当前归属的会话（'' = 新会话）
function persistDrafts() {
  try { sessionStorage.setItem(DRAFTS_KEY, JSON.stringify(drafts)) } catch { /* 存储满则放弃 */ }
}
function stashDraft() {
  const key = draftThread || '__new__'
  if (input.value.trim()) drafts[key] = input.value
  else delete drafts[key]
  persistDrafts()
}
function restoreDraft(tid: string) {
  draftThread = tid
  input.value = drafts[tid || '__new__'] || ''
}
const streaming = ref(false)
const streamHtml = ref('')
const flowEl = ref<HTMLElement | null>(null)
const followLatest = ref(true)
const requestNotice = ref('')
const historyLoading = ref(false)
const historyError = ref('')
const composeLocked = computed(() => historyLoading.value || !!historyError.value)

let abort: AbortController | null = null
let responseVersion = 0
let historyVersion = 0
let pendingTurn: { question: string; mentions: MentionDoc[]; attachments: AttachFile[] } | null = null

// RAG 管线步骤条（v1.7）：stage 事件驱动，粒度=图节点（rewrite/retrieve/generate）
// v1.18.1：第三步动态——收到 tools stage 事件显示「调用工具」（WeKnora 工具调用展示）
const STAGE_STEPS = computed(() => {
  const third = stages.value.tools
    ? { key: 'tools', label: '调用工具' }
    : { key: 'generate', label: '生成回答' }
  return [
    { key: 'rewrite', label: '理解问题' },
    { key: 'retrieve', label: '查询依据' },
    third,
  ].filter((step) => !!stages.value[step.key])
})
const stages = ref<Record<string, string>>({})
const stageDetails = ref<Record<string, string>>({})  // v1.19.4 思考过程：各阶段真实中间结果

function stageState(key: string): 'wait' | 'run' | 'done' {
  const s = stages.value[key]
  return s === 'done' ? 'done' : s === 'running' ? 'run' : 'wait'
}

// 回答来源标识（v1.9.1 / v1.38.0）：后端 final.route + 实际引用共同决定
// 四类可一眼区分——知识库依据 / 联网检索 / 无知识库依据（模型通用知识）/ 闲聊。
// 关键约束：引用为空时绝不能仅凭 route=kb|web 打「知识库依据 / 联网检索」，
// 必须与正文一致（kb 空上下文降级、联网来源被全部过滤均是「未作答」）。
interface SourceBadge { label: string; icon: string; tone: string }
const BADGE = {
  kb: { label: '知识库依据', icon: 'library', tone: 'kb' },
  catalog: { label: '当前知识库清单', icon: 'library', tone: 'kb' },
  web: { label: '联网检索', icon: 'globe', tone: 'web' },
  nobasis: { label: '无知识库依据（模型通用知识）', icon: 'sparkles', tone: 'fallback' },
  tools: { label: '工具调用 · 无知识库依据', icon: 'wrench', tone: 'fallback' },
  casual: { label: '闲聊', icon: 'message-square', tone: 'casual' },
  clarify: { label: '待补充信息 · 已暂停作答', icon: 'message-square', tone: 'clarify' },
  refuse: { label: '未作答 · 知识库无相关内容', icon: 'shield-check', tone: 'refuse' },
  kbDown: { label: '未作答 · 知识库暂不可用', icon: 'shield-check', tone: 'refuse' },
  webNoSource: { label: '未作答 · 联网未获可核验来源', icon: 'shield-check', tone: 'refuse' },
} as const

/** 由路由 + 实际引用推导徽标；引用优先级高于路由（v1.38.0）。 */
function badgeFor(route: string, citations: Citation[]): SourceBadge | null {
  if (!route) return null
  if ((citations || []).some((c) => c.kind === 'web')) return BADGE.web
  if ((citations || []).length) return BADGE.kb
  switch (route) {
    case 'casual': return BADGE.casual
    case 'catalog': return BADGE.catalog
    case 'clarify': return BADGE.clarify
    case 'refuse': return BADGE.refuse
    case 'kb': return BADGE.kbDown      // kb 空上下文 → 暂不可用，不是「知识库依据」
    case 'web': return BADGE.webNoSource // 来源被过滤 → 未获可核验来源，不是「联网检索」
    case 'tools': return BADGE.tools
    default: return BADGE.nobasis       // fallback / direct 等有答案零引用
  }
}

// 引用切片预览浮层（v1.7）：GET /api/docs/chunk 按 (source, chunk_index) 取原文
interface ChunkPop {
  x: number
  y: number
  cite: Citation
  loading: boolean
  error: string
  data: ChunkInfo | null
}
const chunkPop = ref<ChunkPop | null>(null)

const fileName = (s: string) => s.replace(/^.*[\\/]/, '')

// 问题大纲（v1.7）：对话态右侧锚点条，多轮提问时显示
const outline = computed(() =>
  messages.value
    .map((m, i) => ({ i, text: m.content, isQ: m.role === 'user' }))
    .filter((o) => o.isQ),
)

function scrollToQ(i: number) {
  document.getElementById(`q-${i}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

// 模型选择器（v1.8）：内置默认 + /models 返回的第三方配置，选中 id 持久化
const modelId = ref(localStorage.getItem('zhiku_model_id') || '')
const modelConfigs = ref<any[]>([])
const freeModelName = ref('')
const modelPop = ref<{ x: number; y: number } | null>(null)

const modelLabel = computed(() => {
  const sel = modelConfigs.value.find((c) => String(c.id) === modelId.value)
  if (sel) return sel.name
  if (freeModelName.value) return freeModelName.value
  // 未手动选模型：展示所选智能体的专属模型（与后端 agent.model_config_id 口径一致）
  const agent = agents.value.find((a) => String(a.id) === agentId.value)
  const agentCfg = modelConfigs.value.find((c) => c.id === agent?.model_config_id)
  if (agentCfg) return agentCfg.name
  const def = modelConfigs.value.find((c) => c.is_default)
  if (def) return def.name
  return '默认（内置）'
})

// v1.8.5：「默认（内置）」不是某个内置模型，而是按优先级链回落——
// 这里把它的实际落点写出来，避免用户误以为是另一个模型
const builtinMeta = computed(() => {
  if (freeModelName.value) return `${freeModelName.value} · 免费额度`
  const agent = agents.value.find((a) => String(a.id) === agentId.value)
  const agentCfg = modelConfigs.value.find((c) => c.id === agent?.model_config_id)
  if (agentCfg) return `智能体专属：${agentCfg.model_name}`
  const def = modelConfigs.value.find((c) => c.is_default)
  if (def) return def.model_name
  return '未配置默认行'
})

async function loadModelConfigs() {
  try {
    const { data } = await api.get('/models')
    modelConfigs.value = data?.configs || []
    freeModelName.value = data?.chat?.free ? data.chat.model : ''
    if (freeModelName.value && localStorage.getItem('zhiku_model_profile') !== 'free') {
      modelId.value = ''
      localStorage.removeItem('zhiku_model_id')
    }
    if (typeof data?.chat?.free === 'boolean' && !data.offline) {
      localStorage.setItem('zhiku_model_profile', data.chat.free ? 'free' : 'custom')
    }
  } catch { /* 拉取失败仍可使用内置默认 */ }
}

async function toggleModelPop(e: MouseEvent) {
  if (modelPop.value) { modelPop.value = null; return }
  // await 之后浏览器会把 e.currentTarget 置 null——必须先取按钮位置再拉配置
  const r = (e.currentTarget as HTMLElement).getBoundingClientRect()
  if (!modelConfigs.value.length) await loadModelConfigs()
  const W = 280
  const x = Math.max(12, Math.min(r.left, window.innerWidth - W - 16))
  // 输入卡在视口下半部，弹层统一向上展开（is-up: translateY(-100%)）
  modelPop.value = { x, y: r.top - 8 }
}

function pickModel(c: any | null) {
  modelId.value = c ? String(c.id) : ''
  if (c) localStorage.setItem('zhiku_model_id', String(c.id))
  else localStorage.removeItem('zhiku_model_id')
  modelPop.value = null
}

// v1.44.0 员工端快速添加模型：弹层底部入口 → 快速添加弹窗，保存后刷新并自动选中
const quickAddOpen = ref(false)
function openQuickAdd() {
  modelPop.value = null
  quickAddOpen.value = true
}
async function onQuickSaved(cfg: any) {
  await loadModelConfigs()
  pickModel(cfg)
}

// 智能体选择器（v1.8 StageB）：/agents 驱动（内置 + 自定义），选中 id 持久化；
// 与模型弹层同一交互模式（按钮开弹层、点选持久化、点击外部关闭）
interface AgentRow {
  id: number
  name: string
  description: string
  icon: string
  is_builtin: boolean
  enabled?: boolean
  model_config_id?: number | null // v1.8.2：专属模型（未手选模型时的展示与调用口径）
  bindings?: string[]              // v1.8 StageC：@ 弹层提示当前智能体已限定范围
  welcome_message?: string         // v1.8.2：欢迎态开场白
  recommended_questions?: string[] // v1.8.2：欢迎态推荐问题
  attachment_enabled?: boolean     // v1.8.2：关闭时禁用回形针
}
const agents = ref<AgentRow[]>([])
const agentId = ref(localStorage.getItem('zhiku_agent_id') || '')
const agentPop = ref<{ x: number; y: number } | null>(null)

const agentLabel = computed(() => {
  const sel = agents.value.find((a) => String(a.id) === agentId.value)
  return sel?.name || '智能体'
})

async function loadAgents() {
  try {
    const { data } = await api.get('/agents')
    // 停用智能体不进对话选择器（与后端 enabled 守卫口径一致）
    agents.value = (data || []).filter((a: AgentRow) => a.enabled !== false)
    // 本地持久化的智能体已被停用/删除 → 回落到默认
    if (agentId.value && !agents.value.some((a) => String(a.id) === agentId.value)) {
      agentId.value = ''
      localStorage.removeItem('zhiku_agent_id')
    }
  } catch { /* 未登录/异常时选择器展示空态 */ }
}

async function toggleAgentPop(e: MouseEvent) {
  if (agentPop.value) { agentPop.value = null; return }
  // await 之后浏览器会把 e.currentTarget 置 null——必须先取按钮位置再加载
  const r = (e.currentTarget as HTMLElement).getBoundingClientRect()
  if (!agents.value.length) await loadAgents()
  const W = 280
  const x = Math.max(12, Math.min(r.left, window.innerWidth - W - 16))
  // 输入卡在视口下半部，弹层统一向上展开（is-up: translateY(-100%)）
  agentPop.value = { x, y: r.top - 8 }
}

function pickAgent(a: AgentRow | null) {
  agentId.value = a ? String(a.id) : ''
  if (a) localStorage.setItem('zhiku_agent_id', String(a.id))
  else localStorage.removeItem('zhiku_agent_id')
  agentPop.value = null
}

// 检索参数面板（v1.9）：默认值/范围来自 GET /retrieval/defaults（后端 Config 同源），
// 用户改动持久化到 localStorage，发送时仅在「非默认」才随请求下发 params
const PARAM_SLIDERS = [
  { key: 'top_k', label: '召回条数 top_k', hint: '最终注入提示词的切片数', step: 1, min: 1, max: 10 },
  { key: 'hybrid_candidate_k', label: '单路候选 hybrid_k', hint: '向量/BM25 各自召回数量', step: 1, min: 4, max: 16 },
  { key: 'refuse_threshold', label: '拒答阈值（cosine）', hint: '低于该相似度直接拒答', step: 0.01, min: 0, max: 1 },
  { key: 'rerank_refuse_threshold', label: '拒答阈值（rerank）', hint: '重排分数低于该值拒答', step: 0.01, min: 0, max: 1 },
  { key: 'chat_temperature', label: '回答温度', hint: '越低越稳定，越高越发散', step: 0.05, min: 0, max: 1 },
] as const

const paramDefaults = ref<Record<string, any> | null>(null)
const params = ref<Record<string, any> | null>(null)
const ranges = ref<Record<string, [number, number]>>({})
const modeLocked = ref(false)
const paramPop = ref<{ x: number; y: number } | null>(null)
const PARAM_STORAGE_KEY = 'zhiku_retrieval_params'

const paramsDirty = computed(() => {
  if (!params.value || !paramDefaults.value) return false
  return Object.keys(paramDefaults.value).some(
    (k) => JSON.stringify(params.value?.[k]) !== JSON.stringify(paramDefaults.value?.[k]),
  )
})

async function loadRetrievalDefaults() {
  try {
    const r = await fetchRetrievalDefaults()
    paramDefaults.value = r.defaults
    ranges.value = r.ranges || {}
    modeLocked.value = !!r.mode_locked
    // 本机记忆优先，但只接受服务端仍存在的键，避免旧版本脏键混入请求
    const saved = JSON.parse(localStorage.getItem(PARAM_STORAGE_KEY) || '{}')
    const merged: Record<string, any> = { ...r.defaults }
    for (const k of Object.keys(merged)) {
      if (saved[k] !== undefined) merged[k] = saved[k]
    }
    if (r.mode_locked) merged.retrieval_mode = 'vector'
    params.value = merged
  } catch { /* 未登录/离线异常时不显示参数面板 */ }
}

function persistParams() {
  if (params.value) localStorage.setItem(PARAM_STORAGE_KEY, JSON.stringify(params.value))
}

function fmtParam(key: string) {
  const v = params.value?.[key]
  if (v === undefined || v === null) return '—'
  return typeof v === 'number' && !Number.isInteger(v) ? Number(v).toFixed(2) : String(v)
}

function onParamInput(key: string, e: Event) {
  if (!params.value) return
  params.value[key] = Number((e.target as HTMLInputElement).value)
  persistParams()
}

function setMode(mode: 'hybrid' | 'vector') {
  if (!params.value || modeLocked.value) return
  params.value.retrieval_mode = mode
  persistParams()
}

function resetParams() {
  if (!paramDefaults.value) return
  params.value = { ...paramDefaults.value }
  localStorage.removeItem(PARAM_STORAGE_KEY)
}

async function toggleParamPop(e: MouseEvent) {
  if (paramPop.value) { paramPop.value = null; return }
  // await 之后 currentTarget 置空，先取位置（同模型/智能体弹层口径）
  const r = (e.currentTarget as HTMLElement).getBoundingClientRect()
  if (!params.value) await loadRetrievalDefaults()
  const W = 320
  const x = Math.max(12, Math.min(r.left, window.innerWidth - W - 16))
  paramPop.value = { x, y: r.top - 8 }
}

// @ 限定文档（v1.8 StageC）：弹层复用 model-pop 交互模式，多选不关闭；
// 数据源复用 GET /api/docs（已走 FR-029 可见性口径），仅 indexed 可选；
// 发送时 mention_sources 进 extras，发送即清空（单发生效）
interface MentionDoc { source: string; name: string }
const mentionDocs = ref<MentionDoc[]>([])     // 已选
const mentionDocsAll = ref<MentionDoc[]>([])  // 候选全集
// v1.18 对话 KB 多选（chat kb_ids；v1.47.2 起 GET /kbs 全员可读，员工也可按库限定）
const kbOptions = ref<any[]>([])
const selectedKbIds = ref<Set<number>>(new Set())

async function loadKbOptions() {
  try {
    const { data } = await api.get('/kbs', { params: { enabled: 1 } })
    kbOptions.value = data || []
  } catch {
    // v1.47.2：GET /kbs 已开放给全部登录用户（员工也能按库限定检索）；
    // 仅接口异常时兜底空态（不隐藏 KB 区，避免员工误以为功能不存在）
    kbOptions.value = []
  }
}

function toggleKb(id: number) {
  const next = new Set(selectedKbIds.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  selectedKbIds.value = next
}

function clearKbs() {
  selectedKbIds.value = new Set()
}
const mentionPop = ref<{ x: number; y: number } | null>(null)
const mentionQuery = ref('')

const selectedAgent = computed(() => agents.value.find((a) => String(a.id) === agentId.value))

// 欢迎态文案（v1.8.2）：智能体配置的开场白/推荐问题真实展示；未配置回落默认
const heroTitle = computed(() => {
  const a = selectedAgent.value
  return a ? `${a.name}，随时为你服务` : 'Hi，我是知库，让你的知识触手可及'
})
const heroSub = computed(() => {
  const a = selectedAgent.value
  if (a?.welcome_message?.trim()) return a.welcome_message
  if (a?.description) return a.description
  return '基于企业知识库的检索问答，回答附 [n] 引用，全程可溯源'
})
const welcomeQuestions = computed(() => {
  const qs = selectedAgent.value?.recommended_questions || []
  return qs.length ? qs : suggestions
})
// 附件开关（v1.8.2）：智能体关闭附件上传时禁用回形针（后端同口径 400）
const attachDisabled = computed(() => selectedAgent.value?.attachment_enabled === false)
const filteredMentionDocs = computed(() => {
  const q = mentionQuery.value.trim().toLowerCase()
  return q ? mentionDocsAll.value.filter((d) => d.name.toLowerCase().includes(q)) : mentionDocsAll.value
})

const isMentioned = (source: string) => mentionDocs.value.some((d) => d.source === source)

function toggleMention(d: MentionDoc) {
  if (isMentioned(d.source)) mentionDocs.value = mentionDocs.value.filter((x) => x.source !== d.source)
  else mentionDocs.value.push({ source: d.source, name: d.name })
}

function removeMention(source: string) {
  mentionDocs.value = mentionDocs.value.filter((d) => d.source !== source)
}

async function loadMentionDocs() {
  if (mentionDocsAll.value.length) return
  try {
    const { data } = await api.get('/docs')
    mentionDocsAll.value = (data || [])
      .filter((r: any) => r.status === 'indexed')
      .map((r: any) => ({ source: r.source, name: fileName(r.source) }))
  } catch { /* 拉取失败时展示空态 */ }
}

async function toggleMentionPop(e: MouseEvent) {
  if (mentionPop.value) { mentionPop.value = null; return }
  // 注意：await 之后浏览器会把 e.currentTarget 置 null——必须在异步间隙
  // 之前先取按钮位置，否则 getBoundingClientRect 抛 TypeError 弹层打不开
  const r = (e.currentTarget as HTMLElement).getBoundingClientRect()
  await loadMentionDocs()
  loadKbOptions()
  mentionQuery.value = ''
  const W = 300
  const x = Math.max(12, Math.min(r.left, window.innerWidth - W - 16))
  // 垂直翻转：底部输入区向上弹，顶部空间不足时回落向下
  let y = r.top - 336
  if (y < 12) y = r.bottom + 8
  mentionPop.value = { x, y }
}

// 输入 @ 键唤起弹层（锚定 textarea 所在输入卡左缘）
function onInputKey(e: KeyboardEvent) {
  if (e.isComposing || e.keyCode === 229) return
  if (e.key === 'Enter' && !e.shiftKey && !e.ctrlKey && !e.metaKey && !e.altKey) {
    e.preventDefault()
    void send()
    return
  }
  if (e.key === '@' && !mentionPop.value) {
    const r = (e.target as HTMLElement).getBoundingClientRect()
    const W = 300
    const x = Math.max(12, Math.min(r.left + 8, window.innerWidth - W - 16))
    let y = r.top - 336
    if (y < 12) y = r.bottom + 8
    mentionPop.value = { x, y }
    loadMentionDocs()
    loadKbOptions()
  }
}

const suggestions = [
  '介绍一下我们的知识库',
  '你能帮我做什么？',
  '文档是如何切分和向量化的？',
  '怎么根据制度找到原文出处？',
]

// 智能体页入口兼容（v1.8 StageB 前为前端常量 key，现改为后端 agent 表）：
// legacy ?agent=quick|deep|kb|data 按名字映射到内置行；开场白照旧预填
const LEGACY_AGENT_NAMES: Record<string, string> = {
  quick: '快速问答',
  deep: '深度推理',
  kb: '知识库问答',
  data: '数据分析师',
}
const LEGACY_STARTERS: Record<string, string> = {
  quick: '',
  deep: '请分步骤推理：',
  kb: '知识库里关于什么内容比较全？',
  data: '帮我查一下员工花名册里都有谁？',
}

// 附件上传（v1.8 StageD）：选文件 → POST /api/chat/attachments 解析为
// 临时全文（服务端 1 小时过期）→ chips 展示可删；发送时快照进 extras，
// 发送即清空（单发生效）
interface AttachFile { id: string; name: string; chars: number }
const attachFiles = ref<AttachFile[]>([])
const attachInput = ref<HTMLInputElement | null>(null)

function onAttach() {
  if (attachDisabled.value) {
    ElMessage.warning('该智能体未开启附件上传，可在「智能体」配置中开启')
    return
  }
  attachInput.value?.click()
}

async function onAttachChange(e: Event) {
  const el = e.target as HTMLInputElement
  const files = Array.from(el.files || [])
  const version = historyVersion
  el.value = ''  // 清空以允许重复选择同一文件
  for (const f of files) {
    try {
      const r = await uploadChatAttachment(f)
      if (version !== historyVersion) return
      attachFiles.value.push({ id: r.id, name: r.name, chars: r.chars })
      ElMessage.success(`附件已解析：${r.name}（${r.chars} 字）`)
    } catch (err) {
      ElMessage.error((err as Error).message || '附件上传失败')
    }
  }
}

function removeAttach(id: string) {
  attachFiles.value = attachFiles.value.filter((a) => a.id !== id)
}

// 把 [n] 转成可点击引用角标（data-ref 供事件委托定位切片原文）
function citeify(text: string): string {
  return text.replace(/\[(\d+)\]/g, (_, n) => `<sup class="ma-cite" data-ref="${n}"><a href="#ref-${n}">[${n}]</a></sup>`)
}

// 来源卡聚合：同一文件多片段合并为一张卡，仅显示文件名（完整路径冗长且重复暴露盘符）
// v1.9.8：透传附件标记——组内任一引用来自用户附件即整卡渲染「用户附件」徽标
// v1.20.3（V-03）：按 kind 拆分知识库/网页来源，key 带类型前缀避免同名混组；
// 网页以域名展示（标题在展开项的 section 中）
function groupCites(citations: Citation[]) {
  const order: string[] = []
  const map = new Map<string, {
    key: string
    file: string
    kind: 'kb' | 'web'
    attachment: boolean
    items: Array<{ no: number; section: string; score?: number | null; href?: string }>
  }>()
  for (const c of citations) {
    const kind: 'kb' | 'web' = c.kind === 'web' ? 'web' : 'kb'
    const key = `${kind}:${c.source}`
    let file = c.source.replace(/^.*[\\/]/, '')
    if (kind === 'web') {
      try { file = new URL(c.source).hostname || file } catch { /* 非法 URL 用原串 */ }
    }
    let g = map.get(key)
    if (!g) {
      g = { key, file, kind, attachment: false, items: [] }
      map.set(key, g)
      order.push(key)
    }
    if (c.attachment) g.attachment = true
    g.items.push({ no: c.no, section: c.section, score: c.score,
                   href: kind === 'web' ? c.source : undefined })
  }
  return order.map((k) => map.get(k)!)
}

function esc(s: string): string {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}

// 极简 markdown 加粗：**text** → <strong>（在 esc 之后执行，** 原样保留，无注入风险）
function bold(s: string): string {
  return s.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
}

// 渲染答案：转义 → 加粗 → 空行分段（对齐设计稿 .ma-ans p 排版）→ 引用角标
function renderAnswer(text: string): string {
  // v1.18.1 敏感信息掩码（对齐 WeKnora AgentStreamDisplay 展示层打码；
  // 存储/审计保留原文）
  const { text: masked } = maskSecrets(text)
  return masked
    .split(/\n{2,}/)
    .map((p) => `<p>${citeify(bold(esc(p))).replace(/\n/g, '<br>')}</p>`)
    .join('')
}

// 拉取指定会话历史并按问答交错重建消息流
async function loadHistory(id: string) {
  const version = ++historyVersion
  historyLoading.value = true
  historyError.value = ''
  const resp = await api.get(`/sessions/${encodeURIComponent(id)}/history`).catch(() => null)
  if (version !== historyVersion || threadId.value !== id) return
  historyLoading.value = false
  if (!resp) {
    historyError.value = '会话记录加载失败，可以重试或新建会话。'
    return
  }
  const data = resp.data
  const merged: Msg[] = []
  data.forEach((h: any) => {
    merged.push({ role: 'user', content: h.question })
    const citations: Citation[] = h.citations || []
    // v1.38.0：历史记录已持久化 route，优先原值；旧记录（route=NULL）按引用
    // 反推兜底——web 引用→web，有引用→kb，无引用且拒答→refuse，其余留空
    // （旧记录无法区分兜底/闲聊/工具，宁可不标也不冒充「知识库依据」）。
    const histRoute: string = h.route || (h.refused ? 'refuse'
      : citations.some((c: Citation) => c.kind === 'web') ? 'web'
      : citations.length ? 'kb' : '')
    merged.push({
      role: 'assistant', content: h.answer,
      html: renderAnswer(h.answer), citations,
      route: histRoute,
      badge: badgeFor(histRoute, citations),
      question: h.question,  // v1.18.1：反馈定位
      feedback: h.feedback,  // v1.18.1：历史回填反馈态
    })
  })
  messages.value = merged
  goToLatest()
}

async function ask(q: string) {
  if (streaming.value || composeLocked.value) return
  input.value = q
  await send()
}

function streamQuestion(q: string) {
  abort?.abort()
  const version = ++responseVersion
  streaming.value = true
  streamHtml.value = ''
  stages.value = {}
  stageDetails.value = {}
  requestNotice.value = ''
  suggestChips.value = []  // v1.12：新一轮开始清空上一轮追问推荐
  if (!threadId.value) {
    threadId.value = crypto.randomUUID?.() ?? Array.from(crypto.getRandomValues(new Uint8Array(16)),
      (byte) => byte.toString(16).padStart(2, '0')).join('')
  }
  const id = threadId.value
  const isCurrent = () => responseVersion === version && threadId.value === id
  let full = ''
  // @ 限定（v1.8 StageC）：发送前快照，extras 带上后立即清空（单发生效）；
  // 快照数用于 AI 消息「已限定 N 篇文档」徽标
  pendingTurn = { question: q, mentions: mentionDocs.value, attachments: attachFiles.value }
  const mentionSources = pendingTurn.mentions.map((d) => d.source)
  const usedMentions = mentionSources.length
  mentionDocs.value = []
  // 附件（v1.8 StageD）：发送前快照进 extras，发送即清空（单发生效）
  const usedAttach = pendingTurn.attachments.map((a) => ({ id: a.id, name: a.name }))
  attachFiles.value = []
  abort = chatStream(
    q,
    id,
    (delta) => {
      if (!isCurrent()) return
      full += delta
      streamHtml.value = renderAnswer(full)
    },
    (final: FinalEvent) => {
      if (!isCurrent()) return
      // 终态：无 token 事件的分支（拒答/闲聊）也从 final.answer 补全
      const answer = final.answer || full
      const citations = final.citations || []
      messages.value.push({
        role: 'assistant', content: answer,
        html: renderAnswer(answer),
        citations,
        route: final.route,
        badge: badgeFor(final.route, citations),
        mentions: usedMentions || undefined,
        question: q,  // v1.18.1：反馈定位（session 内问题文本唯一）
      })
      streaming.value = false
      streamHtml.value = ''
      pendingTurn = null
      // v1.29.0：新会话首答结束把 session id 回写到 URL。
      // 之前 threadId 只存在于组件内，URL 始终是 /：侧栏无法高亮当前会话，
      // 且再次点「新建会话」时路由不变、watch 不触发，后续提问会续写同一 thread。
      if (!demo && route.name === 'chat' && !route.query.thread) {
        draftThread = id
        void router.replace({ name: 'chat', query: { thread: id } })
      }
      // 通知应用壳侧栏刷新会话列表
      window.dispatchEvent(new Event('zhiku:sessions-updated'))
    },
    (stage, status, detail) => {
      if (!isCurrent()) return
      stages.value = { ...stages.value, [stage]: status }
      // v1.19.4：思考过程面板——阶段事件携带的真实中间结果（改写词/命中片段）
      if (detail) stageDetails.value = { ...stageDetails.value, [stage]: detail }
      // v1.18.1：工具分支收尾（classify 预发了 generate running，tools_node
      // 以 tools done 收尾——同步闭合 generate，指示条第三步切「调用工具」）
      if (stage === 'tools') stages.value = { ...stages.value, generate: 'done' }
    },
    { model_id: modelId.value || undefined, agent_id: agentId.value || undefined,
      mention_sources: mentionSources.length ? mentionSources : undefined,
      attachments: usedAttach.length ? usedAttach : undefined,
      kb_ids: selectedKbIds.value.size ? [...selectedKbIds.value] : undefined,
      // v1.9：仅非默认参数才下发，避免每次请求都携带一遍默认值
      params: paramsDirty.value && params.value ? { ...params.value } : undefined },
    // v1.9.8：请求级 400（@ 引用不存在 / 参数非法 / 智能体停用等）——
    // 终止生成态并弹出后端文案，不再让流式指示条永远停在「生成中」
    (msg: string) => {
      if (isCurrent()) discardStream(msg || '对话请求失败')
    },
    // v1.10.0：首轮回答后后端自动生成会话标题（event: meta）——
    // 刷新侧栏会话列表即可看到新标题（离线/失败后端不触发）
    () => {
      if (isCurrent()) window.dispatchEvent(new Event('zhiku:sessions-updated'))
    },
    // v1.12.0：追问推荐（event: suggest，瞬时事件）——渲染在最后一条回答下方
    (data: { questions?: string[] }) => {
      if (isCurrent()) suggestChips.value = (data.questions || []).slice(0, 3)
    },
  )
}

async function send() {
  const q = input.value.trim()
  if (!q || streaming.value || composeLocked.value) return
  followLatest.value = true
  messages.value.push({ role: 'user', content: q })
  input.value = ''
  // v1.19.3：发送成功即清除该会话的草稿
  delete drafts[draftThread || '__new__']
  persistDrafts()
  streamQuestion(q)
}

// v1.29.0：空白会话页内点「新建会话」——路由已是 /，router.push 不会触发 watch，
// 必须显式复位，否则下一次提问仍写入上一条 thread，侧栏自然看不到新会话。
function discardStream(notice = '') {
  responseVersion++
  abort?.abort()
  abort = null
  if (pendingTurn) {
    if (messages.value.at(-1)?.role === 'user') messages.value.pop()
    input.value = pendingTurn.question
    mentionDocs.value = [...new Map(
      [...pendingTurn.mentions, ...mentionDocs.value].map((doc) => [doc.source, doc]),
    ).values()]
    attachFiles.value = [...new Map(
      [...pendingTurn.attachments, ...attachFiles.value].map((file) => [file.id, file]),
    ).values()]
    pendingTurn = null
    stashDraft()
  }
  streaming.value = false
  streamHtml.value = ''
  stages.value = {}
  stageDetails.value = {}
  requestNotice.value = notice
}

function enterThread(id: string) {
  discardStream()
  stashDraft()
  historyVersion++
  historyLoading.value = false
  historyError.value = ''
  threadId.value = id
  messages.value = []
  followLatest.value = true
  suggestChips.value = []
  openRefs.value = new Set()
  openRefDocs.value = new Set()
  openChunkText.value = new Set()
  chunkTexts.value = {}
  chunkPop.value = null
  mentionDocs.value = []
  attachFiles.value = []
  clearKbs()
  mentionPop.value = null
  restoreDraft(id)
  if (id) void loadHistory(id)
}

function startNewChat() {
  if (route.query.thread && !demo) void router.push({ name: 'chat' })
  else enterThread('')
}
function onNewChatRequest() {
  if (route.name === 'chat') startNewChat()
}

// ===== v1.18.2 引用区交互（对齐 WeKnora：折叠汇总 + 片段原文按需加载）=====
const openRefs = ref<Set<number>>(new Set())        // 展开引用区的消息
const openRefDocs = ref<Set<string>>(new Set())     // 展开片段列表的文档卡（mi:file）
const openChunkText = ref<Set<string>>(new Set())   // 展开全文的片段（mi:no）
const chunkTexts = ref<Record<string, { text?: string; chars?: number; err?: string }>>({})

function toggleRefs(mi: number) {
  const next = new Set(openRefs.value)
  if (next.has(mi)) next.delete(mi)
  else {
    next.add(mi)
    // 首次展开：对全部引用按需拉取片段原文（旧索引/附件降级提示）
    const m = messages.value[mi]
    m?.citations?.forEach((c: Citation) => fetchChunkText(mi, c))
  }
  openRefs.value = next
}

function toggleRefDoc(mi: number, groupKey: string) {
  const key = `${mi}:${groupKey}`
  const next = new Set(openRefDocs.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  openRefDocs.value = next
}

function toggleChunkText(key: string) {
  const next = new Set(openChunkText.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  openChunkText.value = next
}

async function fetchChunkText(mi: number, c: Citation) {
  if (c.kind === 'web') return  // v1.20.3：网页来源无切片，直接看链接
  const key = `${mi}:${c.no}`
  if (chunkTexts.value[key]) return  // 已加载（含错误态）
  if (c.chunk_index == null) {
    chunkTexts.value = { ...chunkTexts.value, [key]: { err: '旧版索引无切片定位，重新入库后可查看原文' } }
    return
  }
  const version = historyVersion
  try {
    const { data } = await api.get('/docs/chunk',
      { params: { source: c.source, chunk_index: c.chunk_index } })
    if (version !== historyVersion) return
    chunkTexts.value = { ...chunkTexts.value,
      [key]: { text: data.content, chars: (data.content || '').length } }
  } catch {
    if (version !== historyVersion) return
    chunkTexts.value = { ...chunkTexts.value, [key]: { err: '片段原文加载失败' } }
  }
}

// ===== v1.18.1 消息操作（复制 / 反馈 / 从这里分叉，对齐 WeKnora）=====
async function copyAnswer(m: any) {
  try {
    await navigator.clipboard.writeText(m.content || '')
    ElMessage.success('已复制到剪贴板')
  } catch {
    ElMessage.error('复制失败（浏览器权限）')
  }
}

async function sendFeedback(m: any, value: number) {
  const next = m.feedback === value ? 0 : value  // 再点取消
  try {
    await api.post(`/sessions/${encodeURIComponent(threadId.value)}/feedback`, {
      question: m.question ?? messages.value[Math.max(0, messages.value.indexOf(m) - 1)]?.content,
      value: next,
    })
    m.feedback = next || undefined
  } catch {
    /* 拦截器已提示 */
  }
}

async function forkFromMessage(index: number) {
  // AI 消息在 index → 第 floor(index/2)+1 轮（消息流 user/AI 交错）
  const turns = Math.floor(index / 2) + 1
  try {
    const { data } = await api.post(`/sessions/${encodeURIComponent(threadId.value)}/fork`, { turns })
    ElMessage.success(`已分叉出新会话（复制前 ${data.copied_turns} 轮）`)
    await router.push({ name: 'chat', query: { thread: data.session_id } })
  } catch {
    /* 拦截器已提示 */
  }
}

// 引用交互（v1.7）：正文角标 / 来源芯片点击 → 切片原文浮层（事件委托）
function onFlowClick(e: MouseEvent) {
  const t = e.target as HTMLElement
  const cite = t.closest<HTMLElement>('.ma-cite')
  if (cite) {
    e.preventDefault() // 阻止 #ref-n 锚点默认滚动，改由浮层接管
    openChunkByRef(cite)
    return
  }
  const sec = t.closest<HTMLElement>('.mar-sec')
  if (sec) openChunkByRef(sec)
}

function openChunkByRef(el: HTMLElement) {
  // v1.20.3（V-03）：网页来源卡片直接打开原链接（无切片可预览）
  const href = el.dataset.href
  if (href) {
    window.open(href, '_blank', 'noopener')
    return
  }
  const isCite = el.classList.contains('ma-cite')
  const no = Number(isCite ? el.dataset.ref : el.dataset.no)
  const mi = Number(el.closest<HTMLElement>('.msg-ai')?.dataset.mi)
  const c = messages.value[mi]?.citations?.find((x) => x.no === no)
  if (!c) return
  if (c.kind === 'web') {
    window.open(c.source, '_blank', 'noopener')
    return
  }
  openChunk(c, el)
}

function openChunk(c: Citation, anchor: HTMLElement) {
  const r = anchor.getBoundingClientRect()
  const H = 260
  let x = Math.min(r.left, window.innerWidth - 380 - 16)
  x = Math.max(12, x)
  let y = r.bottom + 8
  if (y + H > window.innerHeight) y = Math.max(12, r.top - H - 8)
  chunkPop.value = { x, y, cite: c, loading: true, error: '', data: null }
  const pop = chunkPop.value
  // 旧索引引用无 chunk_index → 降级提示，不发请求
  if (c.chunk_index == null) {
    pop.loading = false
    pop.error = '该引用来自旧版索引（无切片定位），重新入库文档后可预览原文'
    return
  }
  api
    .get('/docs/chunk', { params: { source: c.source, chunk_index: c.chunk_index } })
    .then(({ data }) => {
      if (chunkPop.value === pop) {
        pop.data = data
        pop.loading = false
      }
    })
    .catch((err: unknown) => {
      if (chunkPop.value === pop) {
        pop.loading = false
        const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
        pop.error = detail || '切片原文获取失败'
      }
    })
}

// 点击浮层外部关闭（角标/芯片点击由 openChunk 接管，此处跳过）
function onDocClick(e: MouseEvent) {
  const t = e.target as HTMLElement
  if (chunkPop.value && !t.closest('.chunk-pop') && !t.closest('.ma-cite') && !t.closest('.mar-sec')) {
    chunkPop.value = null
  }
  if (modelPop.value && !t.closest('.model-pop') && !t.closest('.pw-model') && !t.closest('.pgt-model')) {
    modelPop.value = null
  }
  if (agentPop.value && !t.closest('.model-pop') && !t.closest('.pw-agent') && !t.closest('.pgt-agent')) {
    agentPop.value = null
  }
  if (mentionPop.value && !t.closest('.mention-pop') && !t.closest('.pw-mention') && !t.closest('.pgt-mention') && !t.closest('.pgt-field') && !t.closest('.pw-field')) {
    mentionPop.value = null
  }
  if (paramPop.value && !t.closest('.param-pop') && !t.closest('.pw-param') && !t.closest('.pgt-param')) {
    paramPop.value = null
  }
}

function stop() {
  discardStream('已停止生成，问题已恢复到输入框。')
}

function onThreadScroll() {
  chunkPop.value = null
  const flow = flowEl.value
  if (flow) followLatest.value = flow.scrollHeight - flow.clientHeight - flow.scrollTop < 72
}

function goToLatest() {
  followLatest.value = true
  void nextTick(() => {
    if (followLatest.value && flowEl.value) flowEl.value.scrollTop = flowEl.value.scrollHeight
  })
}

watch(
  [streamHtml, () => messages.value.length],
  () => {
    if (followLatest.value) goToLatest()
  },
)

onMounted(() => {
  document.addEventListener('click', onDocClick)
  window.addEventListener('zhiku:new-chat', onNewChatRequest)
})

onBeforeUnmount(() => {
  discardStream()
  stashDraft()
  historyVersion++
  document.removeEventListener('click', onDocClick)
  window.removeEventListener('zhiku:new-chat', onNewChatRequest)
})

onMounted(async () => {
  if (!demo && !route.query.thread) {
    const pending = localStorage.getItem('zhiku_thread')
    if (pending) {
      localStorage.removeItem('zhiku_thread')
      void router.replace({ name: 'chat', query: { thread: pending } })
    }
  }
  // 智能体/模型元数据先就位（v1.8.2）：欢迎语、推荐问题、附件开关、
  // 智能体专属模型展示都依赖它，即使 URL 未带 ?agent 也要加载
  await Promise.all([loadAgents(), loadModelConfigs()])
  // 智能体入口（v1.8 StageB）：/?agent=<id 或 legacy key> → 选中智能体 + 预填开场白
  const agent = route.query.agent as string | undefined
  if (agent) {
    await loadAgents()
    let row: AgentRow | undefined
    if (/^\d+$/.test(agent)) {
      row = agents.value.find((a) => String(a.id) === agent)
    } else {
      const name = LEGACY_AGENT_NAMES[agent]
      if (name) row = agents.value.find((a) => a.name === name)
      if (LEGACY_STARTERS[agent] && !input.value) input.value = LEGACY_STARTERS[agent]
    }
    if (row) {
      agentId.value = String(row.id)
      localStorage.setItem('zhiku_agent_id', agentId.value)
      // 内置行按名字反查 legacy 开场白
      const legacyKey = Object.keys(LEGACY_AGENT_NAMES).find(
        (k) => LEGACY_AGENT_NAMES[k] === row!.name,
      )
      if (legacyKey && LEGACY_STARTERS[legacyKey] && !input.value) {
        input.value = LEGACY_STARTERS[legacyKey]
      }
    }
  }
})

restoreDraft('')
watch(
  () => route.query.thread,
  (tid) => {
    if (route.name !== 'chat' || demo) return
    const id = typeof tid === 'string' ? tid : ''
    if (id !== threadId.value) enterThread(id)
  },
  { immediate: true },
)
</script>

<style scoped>
.pgt-root {
  height: 100%;
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

/* ============ 欢迎态 ============ */
.pgt-welcome-zone {
  flex: 1;
  min-height: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 32px 24px;
  overflow-y: auto;
}
.pgt-welcome { width: 780px; max-width: 100%; display: flex; flex-direction: column; align-items: center; }
.pw-badge {
  width: 40px; height: 40px;
  border-radius: var(--zhiku-radius-md);
  background: var(--zhiku-brand-wash);
  color: var(--zhiku-brand-mid);
  display: flex; align-items: center; justify-content: center;
  margin-bottom: 12px;
}
.pw-title { margin: 0 0 8px; font-size: 26px; line-height: 1.25; font-weight: 700; letter-spacing: .01em; text-align: center; }
.pw-sub { margin: 0 0 18px; font-size: 14px; color: var(--zhiku-muted-foreground); text-align: center; }
.pw-cite {
  font-family: var(--zhiku-font-mono); font-size: 11px;
  color: var(--zhiku-brand-mid); background: var(--zhiku-brand-wash);
  border-radius: 999px; padding: 1px 5px;
}
.pw-input-card {
  width: 100%;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: 12px;
  box-shadow: 0 8px 30px -12px rgba(0, 0, 0, .12), 0 1px 2px rgba(0, 0, 0, .04);
  padding: 16px 16px 10px;
  display: flex; flex-direction: column; gap: 8px;
  transition: box-shadow .15s ease;
}
.pw-input-card:focus-within { box-shadow: var(--zhiku-shadow-2); }
.pw-field {
  width: 100%;
  border: none; outline: none; resize: none;
  background: transparent;
  font-family: inherit; font-size: 14px; line-height: 1.6;
  color: var(--zhiku-ink);
}
.pw-field::placeholder { color: var(--zhiku-ink-3); }
.pw-toolbar { display: flex; align-items: center; gap: 8px; }
.pw-model, .pw-agent {
  display: inline-flex; align-items: center; gap: 5px;
  border: 1px solid var(--zhiku-border); background: transparent;
  border-radius: 999px; padding: 4px 10px;
  font-family: var(--zhiku-font-mono); font-size: 11px;
  color: var(--zhiku-ink-2); cursor: default;
}
.pw-agent { cursor: pointer; }
.pw-agent:hover { color: var(--zhiku-brand-mid); border-color: var(--zhiku-brand-mid); }
/* v1.9 检索参数：按钮同智能体样式，非默认时右上角状态点 */
.pw-param, .pgt-param {
  position: relative;
  display: inline-flex; align-items: center; gap: 5px;
  border: 1px solid var(--zhiku-border); background: transparent;
  border-radius: 999px; padding: 4px 10px;
  font-family: var(--zhiku-font-mono); font-size: 11px;
  color: var(--zhiku-ink-2); cursor: pointer;
}
.pw-param:hover, .pgt-param:hover { color: var(--zhiku-brand-mid); border-color: var(--zhiku-brand-mid); }
.pw-param.is-dirty, .pgt-param.is-dirty { color: var(--zhiku-brand-mid); border-color: var(--zhiku-brand-mid); }
.pw-param.is-dirty::after, .pgt-param.is-dirty::after {
  content: ''; position: absolute; top: -2px; right: -2px;
  width: 6px; height: 6px; border-radius: 50%;
  background: var(--zhiku-brand-mid);
}
.pw-attach, .pgt-attach {
  width: 28px; height: 28px; margin-left: auto;
  display: inline-flex; align-items: center; justify-content: center;
  border: none; background: transparent;
  border-radius: 6px; color: var(--zhiku-ink-3); cursor: pointer;
}
.pw-attach:hover, .pgt-attach:hover { background: var(--zhiku-surface-2); color: var(--zhiku-ink-2); }
/* v1.8.2：智能体关闭附件上传 → 回形针置灰不可用 */
.pw-attach.is-off, .pgt-attach.is-off { opacity: .35; cursor: not-allowed; }
.pw-attach.is-off:hover, .pgt-attach.is-off:hover { background: transparent; color: var(--zhiku-ink-3); }
.pw-send, .pgt-send {
  width: 36px; height: 36px; flex-shrink: 0;
  border: none; border-radius: 999px;
  background: var(--zhiku-primary); color: var(--zhiku-primary-foreground);
  display: inline-flex; align-items: center; justify-content: center;
  cursor: pointer; transition: background-color .15s ease, opacity .15s ease;
}
.pw-send:disabled, .pgt-send:disabled { opacity: .45; cursor: not-allowed; }
.pw-send.is-stop, .pgt-send.is-stop { background: var(--zhiku-state-error); }
.pw-chips { display: flex; flex-wrap: wrap; justify-content: center; gap: 8px; margin-top: 14px; }
.pw-chip {
  border: 1px solid var(--zhiku-border); background: var(--zhiku-card);
  border-radius: 999px; padding: 7px 14px;
  font-family: inherit; font-size: 13px; color: var(--zhiku-ink-2);
  cursor: pointer; transition: background-color .15s ease, color .15s ease, border-color .15s ease;
}
.pw-chip:hover { background: var(--zhiku-brand-wash); color: var(--zhiku-brand-mid); border-color: transparent; }

/* ============ 对话态 ============ */
.pgt-thread-zone {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 22px 24px 12px;
}
.pgt-flow { width: 780px; max-width: 100%; margin: 0 auto; display: flex; flex-direction: column; gap: 20px; }

.msg-user {
  align-self: flex-end;
  max-width: 76%;
  background: var(--zhiku-brand-wash);
  color: var(--zhiku-ink);
  border-radius: 14px 14px 4px 14px;
  padding: 10px 14px;
  font-size: 14px; line-height: 1.65;
  white-space: pre-wrap; word-break: break-word;
}
.msg-ai {
  align-self: stretch;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: 4px 14px 14px 14px;
  padding: 14px 16px;
  display: flex; flex-direction: column; gap: 12px;
}
.ma-ans { font-size: 14px; line-height: 1.7; color: var(--zhiku-ink); }
.ma-ans :deep(p) { margin: 0 0 10px; }
.ma-ans :deep(p:last-child) { margin-bottom: 0; }
/* v1.19.3 修复：引用角标经 v-html 渲染、无 scoped 属性，
   原 `.ma-cite :deep(a)` 永远匹配不到 → 退回浏览器默认蓝。
   锚定到带 scoped 属性的 .ma-ans 上才能命中 v-html 内的 sup.ma-cite */
.ma-ans :deep(sup.ma-cite a) {
  font-family: var(--zhiku-font-mono); font-size: 10px;
  color: var(--zhiku-brand-mid); text-decoration: none;
  background: var(--zhiku-brand-wash);
  border-radius: 4px; padding: 1px 4px; margin: 0 1px;
  vertical-align: super; line-height: 1;
  transition: background-color .15s ease, color .15s ease;
}
.ma-ans :deep(sup.ma-cite a:hover) { background: var(--zhiku-brand-mid); color: #fff; }

/* 引用来源聚合卡（v1.5.2 口径保留） */
.ma-refs {
  border-top: 1px dashed var(--zhiku-border);
  padding-top: 10px;
  display: flex; flex-direction: column; gap: 8px;
}
/* ---- v1.18.2 引用区（WeKnora 式：汇总行 + 可展开文档卡 + 片段原文） ---- */
.mar-summary {
  display: inline-flex; align-items: center; gap: 6px;
  border: none; background: transparent; padding: 4px 2px;
  font-family: inherit; font-size: 12px; color: var(--zhiku-ink-2);
  cursor: pointer; border-radius: 6px;
}
.mar-summary:hover { color: var(--zhiku-ink); }
.mar-sum-ic { color: var(--zhiku-brand-mid); }
.mar-sum-arrow { color: var(--zhiku-ink-3); transition: transform .15s ease; }
.mar-sum-arrow.is-open { transform: rotate(180deg); }
.mar-head { font-family: var(--zhiku-font-mono); font-size: 11px; letter-spacing: .06em; color: var(--zhiku-ink-3); margin: 4px 0 6px; }
.ma-ref {
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: 10px;
  padding: 8px 10px;
  display: flex; flex-direction: column; gap: 6px;
}
.mar-doc-row {
  display: flex; align-items: center; gap: 8px; min-width: 0; width: 100%;
  border: none; background: transparent; padding: 2px 0;
  font-family: inherit; cursor: pointer; text-align: left; border-radius: 6px;
}
.mar-doc-row:hover .mar-file { color: var(--zhiku-brand-mid); }
.mar-doc-ic {
  width: 26px; height: 26px; flex-shrink: 0;
  border-radius: 7px; background: var(--zhiku-brand-wash);
  color: var(--zhiku-brand-mid);
  display: inline-flex; align-items: center; justify-content: center;
}
.mar-count { margin-left: auto; flex-shrink: 0; }
.mar-ic { color: var(--zhiku-brand-mid); }
.mar-file { font-size: 13px; font-weight: 600; color: var(--zhiku-ink); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.mar-count {
  flex-shrink: 0;
  font-family: var(--zhiku-font-mono); font-size: 10px;
  color: var(--zhiku-brand-mid); background: var(--zhiku-brand-wash);
  border-radius: 999px; padding: 1px 7px;
}
.mar-att {
  flex-shrink: 0;
  font-size: 10px; font-weight: 600;
  color: var(--info); background: rgba(2, 132, 199, 0.09);
  border-radius: 999px; padding: 1px 7px;
}
/* v1.20.3（V-03）：网页来源徽标 —— 与知识库引用在卡片上一眼可分 */
.mar-kind {
  flex-shrink: 0;
  font-size: 10px; font-weight: 600;
  color: #b45309; background: rgba(217, 119, 6, 0.12);
  border-radius: 999px; padding: 1px 7px;
}
.mar-sec.is-web { cursor: pointer; border-color: rgba(217, 119, 6, 0.35); }
.mar-sec.is-web:hover { border-color: #d97706; background: rgba(217, 119, 6, 0.06); }
.mar-ext {
  font-family: var(--zhiku-font-mono); font-size: 9px; color: #b45309;
  flex-shrink: 0;
}
.mar-web-url {
  font-family: var(--zhiku-font-mono); font-size: 10.5px;
  color: var(--zhiku-ink-3); word-break: break-all;
}
.mar-secs { display: flex; flex-wrap: wrap; gap: 6px; }
.mar-sec {
  display: inline-flex; align-items: center; gap: 5px;
  font-family: inherit; background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: 999px; padding: 2px 8px 2px 3px;
  max-width: 100%;
}
.mar-no {
  font-family: var(--zhiku-font-mono); font-size: 9px;
  color: var(--zhiku-primary-foreground); background: var(--zhiku-primary);
  border-radius: 999px; padding: 1px 5px;
}
.mar-sec-t { font-size: 11px; color: var(--zhiku-ink-2); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 320px; }

.mar-proc { font-size: 11.5px; color: var(--zhiku-ink-3); margin: 2px 0 4px; }
.mar-score {
  margin-left: auto; flex-shrink: 0;
  font-family: var(--zhiku-font-mono); font-size: 10px;
  padding: 1px 7px; border-radius: 999px;
}
.mar-score.is-high { background: var(--zhiku-brand-wash); color: var(--zhiku-brand-mid); }
.mar-score.is-mid { background: #fdf3e3; color: var(--zhiku-state-warning); }
.mar-score.is-low { background: var(--zhiku-surface-2); color: var(--zhiku-ink-3); }
.mar-chunks { display: flex; flex-direction: column; gap: 6px; }
.mar-chunk {
  border-top: 1px dashed var(--zhiku-border);
  padding-top: 6px; display: flex; flex-direction: column; gap: 4px;
}
.mar-chunk-text {
  margin: 0; font-size: 12px; line-height: 1.7; color: var(--zhiku-ink-2);
  white-space: pre-wrap; word-break: break-word;
}
.mar-chunk-text.is-folded {
  max-height: 66px; overflow: hidden;
  mask-image: linear-gradient(180deg, #000 55%, transparent);
  -webkit-mask-image: linear-gradient(180deg, #000 55%, transparent);
}
.mar-chunk-toggle {
  align-self: flex-start; border: none; background: transparent;
  font-family: inherit; font-size: 11.5px; color: var(--zhiku-brand-mid);
  cursor: pointer; padding: 2px 0;
}
.mar-chunk-toggle:hover { text-decoration: underline; }
.mar-chunk-err, .mar-chunk-loading {
  font-size: 11.5px; color: var(--zhiku-ink-3);
}
.mar-chunk-err { color: var(--zhiku-state-warning); }
.pgt-history-status { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; color: var(--zhiku-ink-2); }
.pgt-request-notice { margin: 0; font-size: 13px; color: var(--zhiku-ink-2); }
.pgt-latest {
  border: 1px solid var(--zhiku-border);
  background: var(--zhiku-card);
  color: var(--zhiku-brand-mid);
  border-radius: var(--radius-comp);
  padding: 6px 10px;
  font: inherit;
  cursor: pointer;
}
.pgt-latest:hover { background: var(--zhiku-brand-wash); }
.pgt-latest:focus-visible, .mar-sec:focus-visible {
  outline: 2px solid var(--zhiku-ring);
  outline-offset: 2px;
}

/* 流式骨架 */
.ma-skeleton { display: flex; flex-direction: column; gap: 8px; }
.sk-bar {
  height: 12px; border-radius: 999px;
  background: linear-gradient(90deg, var(--zhiku-surface-2) 25%, var(--zhiku-muted) 50%, var(--zhiku-surface-2) 75%);
  background-size: 200% 100%;
  animation: sk 1.2s ease infinite;
}
@keyframes sk { from { background-position: 200% 0; } to { background-position: -200% 0; } }
.ma-stream-foot { font-size: 12px; color: var(--zhiku-ink-3); }

/* 对话态底部输入区 */
.pgt-input-zone {
  flex-shrink: 0;
  padding: 8px 24px 16px;
  display: flex; flex-direction: column; align-items: center; gap: 6px;
}
.pgt-input-card {
  width: 780px; max-width: 100%;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  box-shadow: var(--zhiku-shadow-1);
  padding: 10px 10px 6px;
  display: flex; flex-direction: column; gap: 4px;
  transition: box-shadow .15s ease;
}
.pgt-input-card:focus-within { box-shadow: var(--zhiku-shadow-2); }
/* v1.19.3：追问推荐 chips——此前无任何样式（挤成一坨），补齐胶囊形态与呼吸感 */
.ma-suggest {
  display: flex; flex-wrap: wrap; align-items: center; gap: 6px;
  margin-top: 10px; padding-top: 10px;
  border-top: 1px dashed var(--zhiku-border);
}
.ma-suggest-ic { color: var(--zhiku-ink-3); flex-shrink: 0; }
.ma-suggest-chip {
  border: 1px solid var(--zhiku-border); background: var(--zhiku-card);
  border-radius: 999px; padding: 5px 12px;
  font-family: inherit; font-size: 12.5px; line-height: 1.4;
  color: var(--zhiku-ink-2); cursor: pointer; text-align: left;
  transition: background-color .15s ease, color .15s ease, border-color .15s ease;
}
.ma-suggest-chip:hover { background: var(--zhiku-brand-wash); color: var(--zhiku-brand-mid); border-color: transparent; }
.pgt-field {
  width: 100%;
  border: none; outline: none; resize: none;
  background: transparent;
  font-family: inherit; font-size: 14px; line-height: 1.6;
  color: var(--zhiku-ink);
}
.pgt-field::placeholder { color: var(--zhiku-ink-3); }
.pgt-toolbar { display: flex; align-items: center; gap: 8px; }
.pgt-model, .pgt-agent {
  display: inline-flex; align-items: center; gap: 5px;
  border: 1px solid var(--zhiku-border); background: transparent;
  border-radius: 999px; padding: 3px 10px;
  font-family: var(--zhiku-font-mono); font-size: 11px;
  color: var(--zhiku-ink-2); cursor: default;
}
.pgt-agent { cursor: pointer; }
.pgt-agent:hover { color: var(--zhiku-brand-mid); border-color: var(--zhiku-brand-mid); }
.pgt-hint { font-size: 11px; color: var(--zhiku-ink-3); }

/* ============ v1.7：RAG 管线步骤条 / 重新生成 / 切片浮层 / 问题大纲 ============ */
/* v1.19.4 思考过程面板（对齐主流 AI 工具：先可见的思考，再流式回答） */
.think {
  background: var(--zhiku-surface-2);
  border: 1px solid var(--zhiku-border);
  border-radius: 10px;
  padding: 10px 12px;
}
.think-head {
  display: flex; align-items: center; gap: 6px;
  font-size: 12px; font-weight: 500; color: var(--zhiku-ink-2);
}
.think-ic { color: var(--zhiku-brand-mid); }
.think-ic.spin { animation: thinkSpin 1.4s linear infinite; }
@keyframes thinkSpin { to { transform: rotate(360deg); } }
.think-steps { margin-top: 8px; display: flex; flex-direction: column; gap: 6px; }
.think-step { display: flex; align-items: baseline; gap: 7px; font-size: 12.5px; color: var(--zhiku-ink-3); }
.think-mark {
  width: 15px; height: 15px; flex-shrink: 0; align-self: center;
  border-radius: 999px; display: inline-flex; align-items: center; justify-content: center;
  border: 1px solid var(--zhiku-border); background: var(--zhiku-card);
  color: var(--zhiku-primary-foreground);
}
.think-dot { width: 5px; height: 5px; border-radius: 999px; background: var(--zhiku-ink-3); }
.think-step.is-run { color: var(--zhiku-ink); }
.think-step.is-run .think-mark { border-color: var(--zhiku-brand-mid); background: var(--zhiku-brand-wash); }
.think-step.is-run .think-dot { background: var(--zhiku-brand-mid); animation: mstPulse 1.1s ease-in-out infinite; }
.think-step.is-done { color: var(--zhiku-ink-2); }
.think-step.is-done .think-mark { border-color: var(--zhiku-brand-mid); background: var(--zhiku-brand-mid); }
.think-d {
  font-family: var(--zhiku-font-mono); font-size: 11px;
  color: var(--zhiku-ink-3); word-break: break-all;
}
.think.is-done { background: transparent; border-color: transparent; padding: 2px 0; }
.think.is-done .think-head { display: none; }
.think-sum { display: flex; flex-wrap: wrap; gap: 5px 12px; font-size: 11px; color: var(--zhiku-ink-3); }
.think-sum-i { display: inline-flex; align-items: center; gap: 4px; }
.think-sum-i :deep(svg) { color: var(--zhiku-brand-mid); }
@keyframes mstPulse { 0%, 100% { opacity: .35; transform: scale(.8); } 50% { opacity: 1; transform: scale(1.25); } }

.ma-actions { display: flex; justify-content: flex-end; }
.ma-regen.is-on { color: var(--zhiku-brand-mid); font-weight: 600; }
.ma-regen {
  display: inline-flex; align-items: center; gap: 5px;
  border: 1px solid var(--zhiku-border); background: transparent;
  border-radius: 999px; padding: 3px 10px;
  font-family: inherit; font-size: 12px; color: var(--zhiku-ink-2);
  cursor: pointer; transition: color .15s ease, border-color .15s ease, background-color .15s ease;
}
.ma-regen:hover { color: var(--zhiku-brand-mid); border-color: var(--zhiku-brand-mid); background: var(--zhiku-brand-wash); }

.mar-sec { cursor: pointer; transition: border-color .15s ease, background-color .15s ease; }
.mar-sec:hover { border-color: var(--zhiku-brand-mid); background: var(--zhiku-brand-wash); }

.chunk-pop {
  position: fixed; z-index: 3000;
  width: 380px; max-width: calc(100vw - 24px);
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-md);
  box-shadow: var(--zhiku-shadow-2);
  display: flex; flex-direction: column; overflow: hidden;
}
.cp-head {
  display: flex; align-items: center; gap: 7px;
  padding: 9px 12px; border-bottom: 1px solid var(--zhiku-border);
  color: var(--zhiku-brand-mid);
}
.cp-file { min-width: 0; font-size: 12.5px; font-weight: 600; color: var(--zhiku-ink); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.cp-sec {
  flex-shrink: 0; max-width: 130px; overflow: hidden;
  text-overflow: ellipsis; white-space: nowrap;
  font-size: 10.5px; color: var(--zhiku-ink-3);
}
.cp-close {
  margin-left: auto; flex-shrink: 0;
  border: none; background: transparent; cursor: pointer;
  color: var(--zhiku-ink-3); font-size: 14px; line-height: 1;
  padding: 2px 5px; border-radius: 4px;
}
.cp-close:hover { background: var(--zhiku-surface-2); color: var(--zhiku-ink); }
.cp-body {
  padding: 10px 12px; max-height: 210px; overflow-y: auto;
  font-size: 12.5px; line-height: 1.75; color: var(--zhiku-ink-2);
  white-space: pre-wrap; word-break: break-word;
}
.cp-note { color: var(--zhiku-ink-3); }
.cp-note.is-err { color: var(--zhiku-state-error); }
.cp-foot {
  padding: 6px 12px; border-top: 1px dashed var(--zhiku-border);
  font-family: var(--zhiku-font-mono); font-size: 10px; color: var(--zhiku-ink-3);
}

/* 模型选择弹层（v1.8） */
.model-pop {
  position: fixed; z-index: 3000;
  width: 280px; max-width: calc(100vw - 24px);
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-md);
  box-shadow: var(--zhiku-shadow-2);
  padding: 6px; display: flex; flex-direction: column; gap: 2px;
}
/* 向上展开变体（v1.8 收口）：输入卡贴近视口底部，弹层从按钮上缘向上翻出 */
.model-pop.is-up { transform: translateY(-100%); }
/* v1.44.1：模型弹层结构收口——头部与底部「添加模型」固定，仅列表区滚动 */
.model-pop.mp-fixed {
  max-height: min(320px, 42vh);
  overflow: visible;
}
.model-pop.mp-fixed .mp-list {
  flex: 1 1 auto;
  min-height: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
}
.model-pop.mp-fixed::-webkit-scrollbar { width: 6px; }
.model-pop.mp-fixed .mp-list::-webkit-scrollbar { width: 6px; }
.model-pop.mp-fixed .mp-list::-webkit-scrollbar-thumb {
  background: var(--zhiku-border); border-radius: 3px;
}
/* 列表型弹层限高（v1.43.0）：模型/智能体条目多时内部滚动，避免整屏遮挡 */
.model-pop.mp-scroll {
  max-height: min(320px, 42vh);
  overflow-y: auto;
  overscroll-behavior: contain;
}
.model-pop.mp-scroll::-webkit-scrollbar { width: 6px; }
.model-pop.mp-scroll::-webkit-scrollbar-thumb {
  background: var(--zhiku-border); border-radius: 3px;
}
/* ============ 检索参数面板（v1.9） ============ */
.param-pop { width: 320px; padding: 0; gap: 0; cursor: default; }
.pp-head {
  display: flex; align-items: center; justify-content: space-between;
  padding: 10px 12px 8px;
  font-size: 12px; font-weight: 600; color: var(--zhiku-ink);
  border-bottom: 1px solid var(--zhiku-border);
}
.pp-reset {
  border: none; background: transparent; padding: 2px 4px;
  font-family: inherit; font-size: 11px; color: var(--zhiku-brand-mid); cursor: pointer;
}
.pp-reset:disabled { color: var(--zhiku-ink-3); cursor: default; opacity: .6; }
.pp-body { display: flex; flex-direction: column; gap: 12px; padding: 10px 12px 8px; }
.pp-row { display: flex; flex-direction: column; gap: 5px; }
.pp-label {
  display: flex; align-items: baseline; justify-content: space-between;
  font-size: 11.5px; color: var(--zhiku-ink-2);
}
.pp-val {
  font-family: var(--zhiku-font-mono); font-size: 11.5px; font-weight: 600;
  color: var(--zhiku-ink);
}
.pp-hint { margin: 0; font-size: 10.5px; line-height: 1.4; color: var(--zhiku-ink-3); }
.pp-seg {
  display: inline-flex; padding: 2px; gap: 2px;
  background: var(--zhiku-surface-2); border-radius: 8px;
}
.pp-seg button {
  flex: 1; border: none; background: transparent; border-radius: 6px;
  padding: 4px 0; font-family: inherit; font-size: 11.5px;
  color: var(--zhiku-ink-2); cursor: pointer;
}
.pp-seg button.on { background: var(--zhiku-card); color: var(--zhiku-brand-mid); font-weight: 600; }
.pp-seg.is-locked button { cursor: not-allowed; opacity: .6; }
.pp-range {
  width: 100%; height: 4px; margin: 2px 0;
  appearance: none; -webkit-appearance: none;
  background: var(--zhiku-surface-2); border-radius: 999px; outline: none;
}
.pp-range::-webkit-slider-thumb {
  -webkit-appearance: none; appearance: none;
  width: 12px; height: 12px; border-radius: 50%;
  background: var(--zhiku-brand-mid); cursor: pointer;
}
.pp-foot {
  padding: 7px 12px 9px; border-top: 1px solid var(--zhiku-border);
  font-size: 10.5px; color: var(--zhiku-ink-3);
}
.mp-head {
  padding: 6px 8px 4px;
  font-size: 10.5px; font-weight: 600; letter-spacing: 0.04em;
  color: var(--zhiku-ink-3);
}
.mp-item {
  display: flex; align-items: center; gap: 8px;
  border: none; background: transparent; text-align: left;
  padding: 7px 8px; border-radius: 6px; cursor: pointer;
}
.mp-item:hover { background: var(--zhiku-surface-2); }
.mp-item.on { background: var(--zhiku-brand-wash); }
.mp-ic { flex-shrink: 0; color: var(--zhiku-ink-3); }
.mp-item.on .mp-ic { color: var(--zhiku-brand-mid); }
.mp-name {
  min-width: 0; font-size: 12.5px; font-weight: 500; color: var(--zhiku-ink);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.mp-meta {
  flex-shrink: 0; margin-left: auto; max-width: 110px; overflow: hidden;
  text-overflow: ellipsis; white-space: nowrap;
  font-family: var(--zhiku-font-mono); font-size: 10px; color: var(--zhiku-ink-3);
}
.mp-check { flex-shrink: 0; color: var(--zhiku-brand-mid); }
.mp-empty { padding: 10px 8px 8px; font-size: 11.5px; color: var(--zhiku-ink-3); }
.mp-manage {
  display: flex; align-items: center; justify-content: center; gap: 5px;
  margin: 2px 6px 6px; padding: 6px 0;
  font-size: 11.5px; color: var(--zhiku-brand-mid);
  border-top: 1px solid var(--zhiku-border);
  text-decoration: none;
}
.mp-manage:hover { filter: brightness(0.95); }
/* v1.47.0 需求1：模型弹层 footer——固定渲染在所有列表项下方的独立容器，
   不随 mp-list 滚动（列表内部滚动时该区域位置恒定） */
.mp-foot {
  flex-shrink: 0;
  margin: 2px 6px 6px;
  border-top: 1px solid var(--zhiku-border);
}
/* v1.44.0 添加模型入口：复用 mp-manage 形态，占满弹层宽度；
   v1.47.0 移入 mp-foot 后去掉自带 margin / border-top（容器已带） */
.mp-add {
  width: 100%;
  margin: 0; border-top: none;
  border: none; background: transparent;
  font-family: inherit; cursor: pointer;
}
.mp-empty-act { cursor: pointer; border-radius: 6px; }
.mp-empty-act:hover { background: var(--zhiku-surface-2, #f1f5f9); color: var(--zhiku-brand-mid, #059669); }

/* ============ @ 限定文档（v1.8 StageC） ============ */
.pw-mention, .pgt-mention {
  display: inline-flex; align-items: center; justify-content: center;
  border: 1px solid var(--zhiku-border); background: transparent;
  border-radius: 999px;
  width: 26px; height: 24px;
  font-family: var(--zhiku-font-mono); font-size: 12.5px;
  color: var(--zhiku-ink-2); cursor: pointer;
}
.pw-mention:hover, .pgt-mention:hover {
  color: var(--zhiku-brand-mid); border-color: var(--zhiku-brand-mid);
}
.mention-pop { width: 300px; }
.mn-search {
  width: calc(100% - 16px);
  margin: 2px 8px 6px;
  font-family: inherit; font-size: 12px;
  color: var(--zhiku-ink);
  background: var(--zhiku-surface-2);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-sm, 6px);
  padding: 6px 9px;
  outline: none;
}
.mn-search:focus { border-color: var(--zhiku-brand-mid); }
.mn-hint {
  margin: 0 8px 6px;
  font-size: 11px; line-height: 1.5;
  color: var(--zhiku-brand-mid);
  background: var(--zhiku-brand-wash);
  border-radius: var(--zhiku-radius-sm, 6px);
  padding: 5px 8px;
}
.mn-kb-row {
  display: flex; align-items: center; gap: 6px; flex-wrap: wrap;
  padding: 2px 0 8px; border-bottom: 1px solid var(--zhiku-border); margin-bottom: 8px;
}
.mn-kb-label { font-size: 11px; color: var(--zhiku-ink-3); flex-shrink: 0; }
.mn-kb-chip {
  border: 1px solid var(--zhiku-border); background: var(--zhiku-card);
  border-radius: 999px; padding: 3px 10px;
  font-family: inherit; font-size: 11.5px; color: var(--zhiku-ink-2); cursor: pointer;
}
.mn-kb-chip.on {
  background: var(--zhiku-brand-wash); border-color: var(--zhiku-primary);
  color: var(--zhiku-brand-mid); font-weight: 500;
}
.mention-chip.is-kb { background: var(--zhiku-brand-wash); }
.mn-list { max-height: 220px; overflow-y: auto; padding: 0 4px; }
.mn-foot {
  display: flex; align-items: center; justify-content: space-between;
  margin-top: 4px; padding: 7px 10px 8px;
  border-top: 1px solid var(--zhiku-border);
  font-size: 11.5px; color: var(--zhiku-ink-3);
}
.mn-done {
  font-size: 11.5px; color: #fff;
  background: var(--zhiku-brand-mid);
  border: none; border-radius: var(--zhiku-radius-sm, 6px);
  padding: 4px 12px; cursor: pointer;
}
.mn-done:hover { filter: brightness(1.05); }
.mention-chips { display: flex; flex-wrap: wrap; gap: 6px; }
.mention-chip {
  display: inline-flex; align-items: center; gap: 5px;
  max-width: 240px;
  font-size: 11.5px;
  color: var(--zhiku-brand-mid);
  background: var(--zhiku-brand-wash);
  border-radius: 999px;
  padding: 3px 5px 3px 9px;
}
.mc-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
/* 附件 chip（v1.8 StageD）：与 @ 文档 chip 同构，暖橙点缀区分「随消息附带」 */
.mention-chip.is-attach { color: #a05a1e; background: #faf1e4; }
.attach-input { display: none; }
.mc-x {
  width: 15px; height: 15px;
  display: inline-flex; align-items: center; justify-content: center;
  border: none; background: transparent;
  border-radius: 50%;
  font-size: 13px; line-height: 1;
  color: inherit; cursor: pointer;
}
.mc-x:hover { background: color-mix(in srgb, var(--zhiku-brand-mid) 18%, transparent); }
.ma-limited {
  display: inline-flex; align-items: center; gap: 4px;
  margin-top: 8px;
  font-size: 11px;
  color: var(--zhiku-brand-mid);
  background: var(--zhiku-brand-wash);
  border-radius: 999px;
  padding: 2px 9px;
}

/* 回答来源标识（v1.9.1）：库内 / 联网 / 通用知识三态一眼可辨。
   v1.19.3 修复：flex 列容器默认 stretch 把胶囊拉满整行 → align-self 收拢；
   并给三态补淡底色（此前只有文字/描边变色，灰底灰边显得像未完成样式） */
.ma-source {
  display: inline-flex; align-items: center; gap: 4px;
  align-self: flex-start;
  margin-top: 8px; margin-right: 6px;
  font-size: 11px; line-height: 1;
  color: var(--zhiku-ink-2);
  background: var(--zhiku-surface-2);
  border: 1px solid var(--zhiku-border);
  border-radius: 999px;
  padding: 4px 10px;
}
.ma-source.is-kb { color: var(--zhiku-brand-mid); border-color: color-mix(in srgb, var(--zhiku-brand-mid) 30%, transparent); background: var(--zhiku-brand-wash); }
.ma-source.is-web { color: #2563EB; border-color: color-mix(in srgb, #2563EB 28%, transparent); background: color-mix(in srgb, #2563EB 7%, transparent); }
.ma-source.is-fallback { color: #B45309; border-color: color-mix(in srgb, #B45309 28%, transparent); background: color-mix(in srgb, #B45309 8%, transparent); }
.ma-source.is-refuse { color: var(--zhiku-ink-2); }
.ma-source.is-clarify { color: var(--zhiku-brand-mid); border-color: color-mix(in srgb, var(--zhiku-brand-mid) 30%, transparent); background: var(--zhiku-brand-wash); }

.pgt-outline {
  position: fixed; right: 20px; top: 50%; transform: translateY(-50%);
  z-index: 40;
  width: 210px; max-height: 52vh; overflow-y: auto;
  display: flex; flex-direction: column; gap: 2px;
  padding: 8px;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  box-shadow: var(--zhiku-shadow-1);
}
.ol-item {
  display: flex; align-items: center; gap: 7px;
  border: none; background: transparent; text-align: left;
  padding: 5px 6px; border-radius: 6px; cursor: pointer;
}
.ol-item:hover { background: var(--zhiku-surface-2); }
.ol-dot { flex-shrink: 0; width: 5px; height: 5px; border-radius: 999px; background: var(--zhiku-ink-3); }
.ol-tx { font-size: 12px; color: var(--zhiku-ink-2); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ol-item:hover .ol-tx { color: var(--zhiku-ink); }
@media (max-width: 1360px) { .pgt-outline { display: none; } }

@media (max-width: 700px) {
  .pw-toolbar, .pgt-toolbar { flex-wrap: wrap; }
  .pw-agent, .pw-model, .pgt-agent, .pgt-model { max-width: 100%; }
  :is(.pw-agent, .pw-model, .pgt-agent, .pgt-model) span {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .pw-send, .pgt-send { margin-left: auto; }
}

@media (prefers-reduced-motion: reduce) {
  .sk-bar { animation: none; }
  .mst-dot { animation: none; }
  .pw-input-card, .pgt-input-card { transition: none; }
}
</style>
