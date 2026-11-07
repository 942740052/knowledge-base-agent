<template>
  <!-- 智能体 v1.8.2（全面对齐 WeKnora 创建智能体）：卡片列表 +
       企业级双栏配置对话框（基础 / 知识检索 / 能力扩展三组十二分区），
       每个配置项均由后端持久化并在对话链路真实生效 -->
  <div class="agv-root">
    <!-- v1.15：WeKnora 式页头（大标题 + 搜索 + 内置过滤 + 新建绿钮） -->
    <div class="agv-head">
      <div class="agv-head-left">
        <h1 class="agv-title"><AppIcon name="bot" :size="22" class="agv-title-ic" /> 智能体</h1>
        <p class="agv-sub">配置和管理您的智能体，自定义对话行为和能力；保存后立即在对话中生效</p>
      </div>
      <div class="agv-head-actions">
        <div class="agv-search">
          <AppIcon name="search" :size="14" class="agv-search-ic" />
          <input v-model.trim="agentSearch" type="text" placeholder="搜索">
        </div>
        <button v-if="isAdmin" type="button" class="agv-add" @click="openForm()">
          <AppIcon name="plus" :size="14" />
          新建智能体
        </button>
      </div>
    </div>
    <div class="agv-filter">
      <button type="button" class="agv-filter-btn" :class="{ on: agentFilter === 'all' }" @click="agentFilter = 'all'">
        全部 {{ agents.length }}
      </button>
      <button type="button" class="agv-filter-btn" :class="{ on: agentFilter === 'builtin' }" @click="agentFilter = 'builtin'">
        内置 {{ agents.filter((a: any) => a.is_builtin).length }}
      </button>
      <button type="button" class="agv-filter-btn" :class="{ on: agentFilter === 'custom' }" @click="agentFilter = 'custom'">
        自定义 {{ agents.filter((a: any) => !a.is_builtin).length }}
      </button>
    </div>

    <div class="agv-grid">
      <div v-for="a in filteredAgents" :key="a.id" class="agv-card-wrap" :class="{ 'is-off': !a.enabled }">
        <button type="button" class="agv-card" @click="start(a)">
          <div class="agv-top">
            <div class="agv-badge" aria-hidden="true"><AppIcon :name="a.icon" :size="18" /></div>
            <div class="agv-name">{{ a.name }}</div>
            <span v-if="a.is_builtin" class="agv-builtin">内置</span>
            <span v-if="!a.enabled" class="agv-off">已停用</span>
          </div>
          <p class="agv-desc">{{ a.description || '未填写描述' }}</p>
          <div class="agv-caps">
            <span class="agv-cap is-mode">
              <AppIcon :name="a.mode === 'reasoning' ? 'brain' : 'zap'" :size="11" />
              {{ modeName(a.mode) }}
            </span>
            <span class="agv-cap">{{ typeName(a.agent_type) }}</span>
            <span v-if="a.bindings.length" class="agv-cap">
              <AppIcon name="file-text" :size="11" />绑定 {{ a.bindings.length }} 篇
            </span>
            <span v-if="a.tools.length" class="agv-cap">
              <AppIcon name="wrench" :size="11" />{{ a.tools.length }} 个工具
            </span>
            <span v-if="a.skills.length" class="agv-cap">{{ a.skills.length }} 项技能</span>
            <span v-if="a.web_search" class="agv-cap">网络搜索</span>
            <span v-if="a.strict_kb" class="agv-cap">仅知识库</span>
            <span v-if="!a.kb_enabled" class="agv-cap">不检索知识库</span>
          </div>
          <div class="agv-cta">
            <span>开始对话</span>
            <AppIcon name="arrow-up-right" :size="13" />
          </div>
        </button>
        <div v-if="isAdmin" class="agv-acts">
          <button type="button" class="agv-btn" @click.stop="openForm(a)">编辑</button>
          <button
            v-if="!a.is_builtin" type="button" class="agv-btn is-danger"
            @click.stop="removeAgent(a)"
          >删除</button>
        </div>
      </div>
      <div v-if="!filteredAgents.length" class="agv-empty">没有匹配的智能体</div>
    </div>

    <!-- 企业级配置对话框：左分区导航 + 右分区表单（对齐 WeKnora 创建智能体） -->
    <div v-if="formOpen" class="agv-mask" @click.self="formOpen = false">
      <div class="agv-dialog">
        <div class="agv-dialog-head">
          <span>{{ editing ? (editing.is_builtin ? '编辑内置智能体' : '编辑智能体') : '创建智能体' }}</span>
          <button type="button" class="agv-close" aria-label="关闭" @click="formOpen = false">
            <AppIcon name="x" :size="14" />
          </button>
        </div>
        <!-- v1.11：类型预设一键填充（对齐 WeKnora agent_type_presets，仅创建态） -->
        <div v-if="!editing && presets.length" class="agv-preset-bar">
          <span class="agv-preset-label">从预设开始</span>
          <select v-model="presetId" class="agv-preset-select">
            <option value="">选择类型预设…</option>
            <option v-for="p in presets" :key="p.id" :value="p.id">{{ p.name }}</option>
          </select>
          <span v-if="presetDesc" class="agv-preset-desc">{{ presetDesc }}</span>
        </div>

        <div class="agv-dialog-body">
          <nav class="agv-nav">
            <div v-for="g in NAV" :key="g.group" class="agv-nav-group">
              <div class="agv-nav-title">{{ g.group }}</div>
              <button
                v-for="it in g.items" :key="it.id" type="button"
                class="agv-nav-item" :class="{ on: active === it.id }"
                @click="active = it.id"
              >
                <AppIcon :name="it.icon" :size="13" />
                <span>{{ it.name }}</span>
                <i v-if="sectionDirty(it.id)" class="agv-nav-dot" aria-hidden="true" />
              </button>
            </div>
          </nav>

          <div class="agv-panel">
            <!-- ============ 基础 ============ -->
            <section v-show="active === 'basic'" class="agv-sec">
              <div class="agv-sec-head">
                <h3>基本信息</h3>
                <p>运行模式决定推理链路，智能体类型决定检索来源</p>
              </div>
              <label class="agv-field">
                <span>运行模式</span>
                <div class="agv-seg">
                  <button
                    v-for="m in catalog.modes" :key="m.id" type="button"
                    class="agv-seg-btn" :class="{ on: form.mode === m.id }"
                    @click="form.mode = m.id"
                  >
                    <b>{{ m.name }}</b>
                    <small>{{ m.desc }}</small>
                  </button>
                </div>
              </label>
              <label class="agv-field">
                <span>智能体类型</span>
                <select v-model="form.agent_type" class="agv-input">
                  <option v-for="t in catalog.agent_types" :key="t.id" :value="t.id">{{ t.name }}</option>
                </select>
                <small class="agv-hint">{{ typeDesc }}</small>
              </label>
              <label class="agv-field">
                <span>名称 <em>*</em></span>
                <input v-model.trim="form.name" class="agv-input" placeholder="如 合同审查助手" />
              </label>
              <label class="agv-field">
                <span>描述</span>
                <input v-model.trim="form.description" class="agv-input" placeholder="一句话说明适用场景" />
              </label>
              <div class="agv-field">
                <span>图标</span>
                <div class="agv-icons">
                  <button
                    v-for="ic in ICONS" :key="ic" type="button"
                    class="agv-icon" :class="{ on: form.icon === ic }"
                    @click="form.icon = ic"
                  ><AppIcon :name="ic" :size="15" /></button>
                </div>
              </div>
              <div class="agv-row-toggle">
                <div>
                  <b>长期记忆</b>
                  <small>从对话中提炼并注入用户偏好（需用户在个人中心确认）</small>
                </div>
                <button
                  type="button" class="agv-switch" :class="{ on: form.long_term_memory }"
                  role="switch" :aria-checked="form.long_term_memory"
                  @click="form.long_term_memory = !form.long_term_memory"
                ><i /></button>
              </div>
              <div class="agv-row-toggle">
                <div>
                  <b>启用智能体</b>
                  <small>停用后不出现在对话选择器，已有会话不受影响</small>
                </div>
                <button
                  type="button" class="agv-switch" :class="{ on: form.enabled }"
                  role="switch" :aria-checked="form.enabled"
                  @click="form.enabled = !form.enabled"
                ><i /></button>
              </div>
            </section>

            <section v-show="active === 'prompt'" class="agv-sec">
              <div class="agv-sec-head">
                <h3>提示词</h3>
                <p>系统人设：注入每一轮回答的 system 提示词，约束角色、风格与边界</p>
              </div>
              <label class="agv-field">
                <span>系统提示词</span>
                <textarea
                  v-model="form.prompt" rows="10" class="agv-input"
                  placeholder="如：你是合同审查专家。只输出风险清单，每条一行，不展开解释。"
                />
              </label>
            </section>

            <section v-show="active === 'model'" class="agv-sec">
              <div class="agv-sec-head">
                <h3>模型配置</h3>
                <p>专属对话模型与采样参数；不选模型则跟随全局默认</p>
              </div>
              <label class="agv-field">
                <span>对话模型</span>
                <select v-model="form.model_config_id" class="agv-input">
                  <option :value="null">跟随全局默认模型</option>
                  <option v-for="m in models" :key="m.id" :value="m.id">
                    {{ m.name }}（{{ m.model_name }}）{{ m.is_default ? ' · 默认' : '' }}
                  </option>
                </select>
                <small class="agv-hint">模型在「模型管理」中添加；离线模式下统一使用离线演示模型</small>
              </label>
              <div class="agv-two">
                <label class="agv-field">
                  <span>温度 temperature</span>
                  <input v-model.number="form.temperature" type="number" step="0.1" min="0" max="2" class="agv-input" placeholder="跟随模型" />
                  <small class="agv-hint">0~2，越大越发散；留空用模型默认</small>
                </label>
                <label class="agv-field">
                  <span>Top P</span>
                  <input v-model.number="form.top_p" type="number" step="0.05" min="0.05" max="1" class="agv-input" placeholder="跟随模型" />
                  <small class="agv-hint">0.05~1，核采样阈值</small>
                </label>
              </div>
              <label class="agv-field">
                <span>最大输出 tokens</span>
                <input v-model.number="form.max_tokens" type="number" step="1" min="1" max="32768" class="agv-input" placeholder="跟随模型" />
              </label>
            </section>

            <section v-show="active === 'history'" class="agv-sec">
              <div class="agv-sec-head">
                <h3>多轮对话</h3>
                <p>控制带给模型的历史上下文长度，过大易挤占知识库片段</p>
              </div>
              <label class="agv-field">
                <span>历史对话轮数</span>
                <input v-model.number="form.history_rounds" type="number" min="0" max="20" class="agv-input" />
                <small class="agv-hint">0 = 不携带历史（每轮独立）；建议 4~8 轮</small>
              </label>
            </section>

            <section v-show="active === 'recommended'" class="agv-sec">
              <div class="agv-sec-head">
                <h3>问题推荐</h3>
                <p>进入对话空态展示的欢迎语与推荐问题，点击即发送</p>
              </div>
              <label class="agv-field">
                <span>欢迎语</span>
                <input v-model.trim="form.welcome_message" class="agv-input" placeholder="如：我是合同审查助手，把合同发给我吧。" />
              </label>
              <label class="agv-field">
                <span>推荐问题（每行一条）</span>
                <textarea v-model="questionsText" rows="5" class="agv-input" placeholder="公司年假有几天？&#10;报销流程是什么样的？" />
              </label>
            </section>

            <!-- ============ 知识检索 ============ -->
            <section v-show="active === 'kb'" class="agv-sec">
              <div class="agv-sec-head">
                <h3>知识库</h3>
                <p>开启后按文档分块检索作答；可绑定文档收窄检索范围</p>
              </div>
              <div class="agv-row-toggle">
                <div>
                  <b>知识库检索</b>
                  <small>关闭后该智能体不再检索知识库（适合纯对话 / 全网搜索形态）</small>
                </div>
                <button
                  type="button" class="agv-switch" :class="{ on: form.kb_enabled }"
                  role="switch" :aria-checked="form.kb_enabled"
                  @click="form.kb_enabled = !form.kb_enabled"
                ><i /></button>
              </div>
              <div class="agv-row-toggle" :class="{ 'is-disabled': !form.kb_enabled }">
                <div>
                  <b>仅使用知识库作答（严格模式）</b>
                  <small>未命中时直接说明，不用通用知识兜底，也不转全网搜索</small>
                </div>
                <button
                  type="button" class="agv-switch" :class="{ on: form.strict_kb }"
                  role="switch" :aria-checked="form.strict_kb"
                  :disabled="!form.kb_enabled"
                  @click="form.strict_kb = !form.strict_kb"
                ><i /></button>
              </div>
              <div class="agv-field" :class="{ 'is-disabled': !form.kb_enabled }">
                <span>绑定文档（不选 = 全库检索）</span>
                <div class="agv-bind-list">
                  <label v-for="d in docs" :key="d.source" class="agv-bind">
                    <input
                      type="checkbox" :disabled="!form.kb_enabled"
                      :checked="form.bindings.includes(d.source)"
                      @change="toggleBind(d.source, $event)"
                    />
                    <span class="agv-bind-name">{{ fileName(d.source) }}</span>
                  </label>
                  <div v-if="!docs.length" class="agv-bind-empty">暂无文档，先到「知识库」上传</div>
                </div>
              </div>
            </section>

            <section v-show="active === 'web'" class="agv-sec">
              <div class="agv-sec-head">
                <h3>网络搜索</h3>
                <p>联网检索最新资讯；全网搜索 / 混合检索类型强制启用此开关</p>
              </div>
              <div class="agv-row-toggle" :class="{ 'is-disabled': webForced }">
                <div>
                  <b>启用网络搜索</b>
                  <small v-if="webForced">当前类型为「全网搜索 / 混合检索」，联网能力已强制启用</small>
                  <small v-else>服务端需配置 TAVILY_API_KEY；未配置时会在回答中明确提示</small>
                </div>
                <button
                  type="button" class="agv-switch" :class="{ on: form.web_search }"
                  role="switch" :aria-checked="form.web_search"
                  :disabled="webForced"
                  @click="form.web_search = !form.web_search"
                ><i /></button>
              </div>
              <div class="agv-note">
                类型说明：知识库问答 = 只查库；全网搜索 = 只联网；混合检索 = 先查库，
                未命中自动转联网。
              </div>
            </section>

            <!-- ============ 能力扩展 ============ -->
            <section v-show="active === 'attachment'" class="agv-sec">
              <div class="agv-sec-head">
                <h3>附件上传</h3>
                <p>允许在对话中上传 .md/.txt/.pdf/.docx，作为当轮参考资料</p>
              </div>
              <div class="agv-row-toggle">
                <div>
                  <b>允许上传附件</b>
                  <small>关闭后对话输入框的回形针入口禁用，接口层同步拒绝</small>
                </div>
                <button
                  type="button" class="agv-switch" :class="{ on: form.attachment_enabled }"
                  role="switch" :aria-checked="form.attachment_enabled"
                  @click="form.attachment_enabled = !form.attachment_enabled"
                ><i /></button>
              </div>
            </section>

            <section v-show="active === 'tools'" class="agv-sec">
              <div class="agv-sec-head">
                <h3>工具配置</h3>
                <p>勾选后模型可调用对应工具；未勾选的工具不会装载也不会触发路由</p>
              </div>
              <div class="agv-check-list">
                <label v-for="t in catalog.tools" :key="t.id" class="agv-check">
                  <input
                    type="checkbox" :checked="form.tools.includes(t.id)"
                    @change="toggleIn('tools', t.id, $event)"
                  />
                  <span class="agv-check-body">
                    <b>{{ t.name }}</b>
                    <small>{{ t.desc }}</small>
                  </span>
                </label>
              </div>
            </section>

            <section v-show="active === 'mcp'" class="agv-sec">
              <div class="agv-sec-head">
                <h3>MCP 服务</h3>
                <p>从集成中心勾选已接入的 MCP 服务（v1.13 注册表引用；停用即生效）</p>
              </div>
              <div class="agv-mcp-pick">
                <label v-for="svc in mcpCatalog" :key="svc.id" class="agv-mcp-svc">
                  <input
                    type="checkbox" :checked="pickedServiceIds.has(svc.id)"
                    @change="toggleSvc(svc.id, $event)"
                  >
                  <span class="agv-mcp-svc-name">{{ svc.name }}</span>
                  <span class="agv-mcp-svc-meta">{{ svc.transport === 'stdio' ? 'stdio' : '远程' }}
                    · {{ (svc.tool_names || []).length || '?' }} 工具</span>
                </label>
                <div v-if="!mcpCatalog.length" class="agv-note">
                  集成中心还没有接入 MCP 服务——先到「管理 → 集成中心」接入
                </div>
              </div>
              <!-- 旧内联配置（v1.8.2 兼容，只读展示） -->
              <div v-for="(s, i) in legacyMcpRows" :key="'lg' + i" class="agv-mcp is-legacy">
                <div class="agv-mcp-head">
                  <span class="agv-mcp-legacy-tag">内联配置（旧）</span>
                  <input :value="s.name" class="agv-input" readonly />
                </div>
              </div>
              <div class="agv-note">
                服务在「管理 → 集成中心」统一接入与连接测试；对话时按需拉起 stdio 进程，
                连接失败自动降级为空工具集，不影响问答主流程。在集成中心停用服务即对所有智能体生效。
              </div>
            </section>

            <section v-show="active === 'skills'" class="agv-sec">
              <div class="agv-sec-head">
                <h3>技能</h3>
                <p>回答风格与流程模块，选择后拼入系统提示词</p>
              </div>
              <div class="agv-check-list">
                <label v-for="s in catalog.skills" :key="s.id" class="agv-check">
                  <input
                    type="checkbox" :checked="form.skills.includes(s.id)"
                    @change="toggleIn('skills', s.id, $event)"
                  />
                  <span class="agv-check-body">
                    <b>{{ s.name }}</b>
                    <small>{{ s.desc }}</small>
                  </span>
                </label>
              </div>
            </section>
          </div>
        </div>

        <div class="agv-dialog-foot">
          <span v-if="editing?.is_builtin" class="agv-foot-note">内置智能体可编辑但不可删除</span>
          <div class="agv-foot-acts">
            <button type="button" class="agv-btn" @click="formOpen = false">取消</button>
            <button type="button" class="agv-btn is-primary" :disabled="saving" @click="save">
              {{ saving ? '保存中…' : (editing ? '保存修改' : '创建智能体') }}
            </button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import api from '../api/client'
import AppIcon from '../components/AppIcon.vue'

const router = useRouter()

interface McpRow {
  service_id?: number  // v1.13 集成中心注册表引用（回填与保存都依赖它，丢失即清空绑定）
  name: string
  transport: string
  command: string
  args: string[]
  argsText?: string
  url: string
  enabled: boolean
}
interface AgentRow {
  id: number
  name: string
  description: string
  icon: string
  prompt: string
  bindings: string[]
  is_builtin: boolean
  mode: string
  agent_type: string
  model_config_id: number | null
  temperature: number | null
  top_p: number | null
  max_tokens: number | null
  history_rounds: number
  welcome_message: string
  recommended_questions: string[]
  kb_enabled: boolean
  strict_kb: boolean
  web_search: boolean
  attachment_enabled: boolean
  tools: string[]
  mcp_servers: McpRow[]
  skills: string[]
  long_term_memory: boolean
  enabled: boolean
}

const agents = ref<AgentRow[]>([])
// v1.15：WeKnora 式搜索与内置/自定义过滤
const agentSearch = ref('')
const agentFilter = ref<'all' | 'builtin' | 'custom'>('all')
const filteredAgents = computed(() => {
  let rows = agents.value
  if (agentFilter.value === 'builtin') rows = rows.filter((a) => a.is_builtin)
  else if (agentFilter.value === 'custom') rows = rows.filter((a) => !a.is_builtin)
  const kw = agentSearch.value.toLowerCase()
  if (kw) rows = rows.filter((a) => (a.name || '').toLowerCase().includes(kw))
  return rows
})
const docs = ref<any[]>([])
const models = ref<any[]>([])
const catalog = ref<any>({ modes: [], agent_types: [], tools: [], skills: [] })
const isAdmin = (() => {
  try { return JSON.parse(sessionStorage.getItem('zhiku_user') || '{}')?.role === 'admin' }
  catch { return false }
})()

const ICONS = ['bot', 'zap', 'brain', 'library', 'bar-chart-3', 'file-text', 'users', 'wrench']

const NAV = [
  { group: '基础', items: [
    { id: 'basic', name: '基本信息', icon: 'bot' },
    { id: 'prompt', name: '提示词', icon: 'quote' },
    { id: 'model', name: '模型配置', icon: 'cpu' },
    { id: 'history', name: '多轮对话', icon: 'message-square' },
    { id: 'recommended', name: '问题推荐', icon: 'sparkles' },
  ] },
  { group: '知识检索', items: [
    { id: 'kb', name: '知识库', icon: 'library' },
    { id: 'web', name: '网络搜索', icon: 'globe' },
  ] },
  { group: '能力扩展', items: [
    { id: 'attachment', name: '附件上传', icon: 'paperclip' },
    { id: 'tools', name: '工具配置', icon: 'wrench' },
    { id: 'mcp', name: 'MCP 服务', icon: 'plug' },
    { id: 'skills', name: '技能', icon: 'layers' },
  ] },
]

const formOpen = ref(false)
const editing = ref<AgentRow | null>(null)
const saving = ref(false)
const active = ref('basic')
const form = ref<any>({})
const questionsText = ref('')

const typeDesc = computed(() =>
  catalog.value.agent_types?.find((t: any) => t.id === form.value.agent_type)?.desc || '')

// v1.8.4：类型与网络搜索联动——web/hybrid 隐含联网，开关置为只读并强制开启，
// 与后端 400 校验、运行时归一化三处口径一致
const webForced = computed(() => ['web', 'hybrid'].includes(form.value.agent_type))
watch(() => form.value.agent_type, (t: string) => {
  if (t === 'web' || t === 'hybrid') form.value.web_search = true
})
const modeName = (m: string) => catalog.value.modes?.find((x: any) => x.id === m)?.name || m
const typeName = (t: string) => catalog.value.agent_types?.find((x: any) => x.id === t)?.name || t
const fileName = (s: string) => s.replace(/^.*[\\/]/, '')

// ===== v1.11 类型预设（对齐 WeKnora agent_type_presets）=====
const presets = ref<any[]>([])
const presetId = ref('')
const presetDesc = computed(() =>
  presets.value.find((p) => p.id === presetId.value)?.desc || '')

async function loadPresets() {
  try {
    const { data } = await api.get('/agents/type-presets')
    presets.value = data.presets || []
  } catch {
    /* 静默：预设加载失败不影响表单 */
  }
}

watch(presetId, (id) => {
  const p = presets.value.find((x) => x.id === id)
  if (!p) return
  // 只覆盖预设声明的键，其余保持当前表单值
  form.value = { ...form.value, ...p.config }
  ElMessage.success(`已套用预设「${p.name}」，可继续微调`)
})

function defaults() {
  return {
    name: '', description: '', icon: 'bot', prompt: '', bindings: [],
    mode: 'fast', agent_type: 'rag', model_config_id: null,
    temperature: null, top_p: null, max_tokens: null,
    history_rounds: 6, welcome_message: '', recommended_questions: [],
    kb_enabled: true, strict_kb: false, web_search: false, attachment_enabled: true,
    tools: [], mcp_servers: [], skills: [],
    long_term_memory: true, enabled: true,
  }
}

function toMcpRows(list: McpRow[]): McpRow[] {
  return (list || []).map((s) => ({
    service_id: s.service_id,  // v1.19.1 修复：回填必须保留注册表引用 id，否则打开编辑再保存会清空 MCP 绑定
    name: s.name || '', transport: s.transport || 'stdio',
    command: s.command || '', args: [...(s.args || [])],
    argsText: (s.args || []).join(' '), url: s.url || '',
    enabled: s.enabled !== false,
  }))
}

/** 分区是否偏离默认值（用于左侧导航小圆点提示） */
function sectionDirty(id: string): boolean {
  if (!editing.value) return false
  const d = defaults() as any
  const map: Record<string, string[]> = {
    basic: ['mode', 'agent_type', 'name', 'description', 'icon', 'long_term_memory', 'enabled'],
    prompt: ['prompt'], model: ['model_config_id', 'temperature', 'top_p', 'max_tokens'],
    history: ['history_rounds'], recommended: ['welcome_message', 'recommended_questions'],
    kb: ['kb_enabled', 'strict_kb', 'bindings'], web: ['web_search'], attachment: ['attachment_enabled'],
    tools: ['tools'], mcp: ['mcp_servers'], skills: ['skills'],
  }
  return (map[id] || []).some((k) =>
    JSON.stringify(form.value[k]) !== JSON.stringify((editing.value as any)[k] ?? d[k]))
}

async function loadAgents() {
  const { data } = await api.get('/agents')
  agents.value = data
}

async function loadRefs() {
  const jobs: Promise<any>[] = []
  if (!docs.value.length) jobs.push(api.get('/docs').then(({ data }) => { docs.value = data || [] }).catch(() => {}))
  if (!models.value.length) jobs.push(api.get('/models').then(({ data }) => { models.value = data?.configs || [] }).catch(() => {}))
  if (!catalog.value.tools?.length) jobs.push(api.get('/agents/catalog').then(({ data }) => { catalog.value = data }).catch(() => {}))
  await Promise.all(jobs)
}

function start(a: AgentRow) {
  if (!a.enabled) { ElMessage.warning('该智能体已停用，请先在编辑中启用'); return }
  router.push({ name: 'chat', query: { agent: String(a.id) } })
}

function openForm(a?: AgentRow) {
  editing.value = a || null
  active.value = 'basic'
  presetId.value = ''  // v1.11：预设选择只在创建态展示，打开时重置
  if (a) {
    form.value = {
      name: a.name, description: a.description, icon: a.icon, prompt: a.prompt,
      bindings: [...(a.bindings || [])], mode: a.mode || 'fast',
      agent_type: a.agent_type || 'rag', model_config_id: a.model_config_id ?? null,
      temperature: a.temperature ?? null, top_p: a.top_p ?? null,
      max_tokens: a.max_tokens ?? null, history_rounds: a.history_rounds ?? 6,
      welcome_message: a.welcome_message || '',
      recommended_questions: [...(a.recommended_questions || [])],
      kb_enabled: a.kb_enabled !== false, strict_kb: !!a.strict_kb,
      web_search: !!a.web_search,
      attachment_enabled: a.attachment_enabled !== false,
      tools: [...(a.tools || [])], mcp_servers: toMcpRows(a.mcp_servers),
      skills: [...(a.skills || [])], long_term_memory: a.long_term_memory !== false,
      enabled: a.enabled !== false,
    }
    questionsText.value = (a.recommended_questions || []).join('\n')
  } else {
    form.value = defaults()
    questionsText.value = ''
  }
  formOpen.value = true
  loadRefs()
  // v1.13：回填注册表选中态（service_id 项）
  pickedServiceIds.value = new Set(
    (form.value.mcp_servers || [])
      .filter((r: any) => r.service_id != null)
      .map((r: any) => r.service_id))
  loadMcpCatalog()
}

function toggleBind(source: string, e: Event) {
  const on = (e.target as HTMLInputElement).checked
  const list = new Set<string>(form.value.bindings)
  if (on) list.add(source)
  else list.delete(source)
  form.value.bindings = [...list]
}

function toggleIn(key: 'tools' | 'skills', id: string, e: Event) {
  const on = (e.target as HTMLInputElement).checked
  const list = new Set<string>(form.value[key])
  if (on) list.add(id)
  else list.delete(id)
  form.value[key] = [...list]
}

// ===== v1.13 MCP 注册表多选（集成中心引用制）=====
const mcpCatalog = ref<any[]>([])
const pickedServiceIds = ref<Set<number>>(new Set())
// 旧内联配置（无 service_id 的 v1.8.2 项）：兼容展示与提交
const legacyMcpRows = computed(() =>
  (form.value.mcp_servers || []).filter((r: any) => r.service_id == null))

async function loadMcpCatalog() {
  try {
    const { data } = await api.get('/mcp-services', { params: { enabled: 1 } })
    mcpCatalog.value = data
  } catch {
    /* 静默：目录加载失败不阻断表单 */
  }
}

function toggleSvc(id: number, e: Event) {
  const on = (e.target as HTMLInputElement).checked
  const rows: any[] = form.value.mcp_servers || []
  const rest = rows.filter((r) => r.service_id == null)  // 旧内联保留
  if (on) {
    form.value.mcp_servers = [...rest, { service_id: id, enabled: true }]
    pickedServiceIds.value = new Set([...pickedServiceIds.value, id])
  } else {
    form.value.mcp_servers = rest
    const next = new Set(pickedServiceIds.value)
    next.delete(id)
    pickedServiceIds.value = next
  }
}

async function save() {
  if (!form.value.name) { ElMessage.warning('名称必填'); return }
  if (form.value.model_config_id === '' ) form.value.model_config_id = null
  saving.value = true
  try {
    const payload: any = { ...form.value }
    payload.recommended_questions = questionsText.value
      .split('\n').map((s) => s.trim()).filter(Boolean)
    payload.mcp_servers = (payload.mcp_servers || []).map((s: any) => {
      if (s.service_id != null) return { service_id: s.service_id, enabled: true }  // v1.13 注册表引用
      return {
        name: s.name, transport: s.transport, command: s.command,
        args: (s.argsText || '').split(/\s+/).filter(Boolean),
        url: s.url, enabled: s.enabled,
      }
    })
    // 数值留空 = 跟随模型默认（null），避免空字符串触发后端校验失败
    for (const k of ['temperature', 'top_p', 'max_tokens']) {
      if (payload[k] === '' || payload[k] === undefined) payload[k] = null
    }
    if (editing.value) await api.patch(`/agents/${editing.value.id}`, payload)
    else await api.post('/agents', payload)
    ElMessage.success('已保存，配置即时生效')
    formOpen.value = false
    await loadAgents()
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '保存失败')
  } finally {
    saving.value = false
  }
}

async function removeAgent(a: AgentRow) {
  if (!confirm(`确认删除智能体「${a.name}」？`)) return
  await api.delete(`/agents/${a.id}`)
  ElMessage.success('已删除')
  await loadAgents()
}

onMounted(async () => {
  await loadAgents()
  await loadRefs()
  loadPresets()
})
</script>

<style scoped>
.agv-root { display: flex; flex-direction: column; padding: 0 28px 28px; gap: 16px; }

/* ---- v1.15 WeKnora 式页头 ---- */
.agv-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; flex-wrap: wrap; }
.agv-head-left { min-width: 0; }
.agv-title {
  display: flex; align-items: center; gap: 8px;
  margin: 0 0 4px; font-size: 22px; font-weight: 700; color: var(--zhiku-ink);
}
.agv-title-ic { color: var(--zhiku-primary); }
.agv-sub { margin: 0; font-size: 13px; color: var(--zhiku-ink-2); }
.agv-head-actions { display: flex; align-items: center; gap: 10px; }
.agv-search {
  display: flex; align-items: center; gap: 8px; width: 200px; height: 36px;
  padding: 0 12px; background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border); border-radius: 8px; cursor: text;
}
.agv-search:focus-within { border-color: var(--zhiku-ring); }
.agv-search-ic { color: var(--zhiku-ink-3); flex-shrink: 0; }
.agv-search input { flex: 1; min-width: 0; border: 0; outline: 0; background: transparent; font-family: inherit; font-size: 13px; color: var(--zhiku-ink); }
.agv-filter { display: inline-flex; gap: 2px; height: 34px; padding: 3px; background: var(--zhiku-card); border: 1px solid var(--zhiku-border); border-radius: var(--zhiku-radius-md); align-self: flex-start; }
.agv-filter-btn {
  height: 28px; padding: 0 14px; border: none; background: transparent;
  border-radius: 6px; font-family: inherit; font-size: 12.5px;
  color: var(--zhiku-ink-2); cursor: pointer;
}
.agv-filter-btn.on { background: var(--zhiku-brand-wash); color: var(--zhiku-brand-mid); font-weight: 500; }
.agv-empty { padding: 36px 16px; text-align: center; font-size: 13px; color: var(--zhiku-ink-3); }
.agv-add {
  display: inline-flex; align-items: center; gap: 5px;
  font-size: 12.5px; font-weight: 500;
  color: var(--zhiku-brand-mid); background: var(--zhiku-brand-wash);
  border: 1px solid transparent; border-radius: var(--zhiku-radius-md);
  padding: 7px 13px; cursor: pointer;
}
.agv-add:hover { filter: brightness(0.97); }
.agv-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(270px, 1fr)); gap: 16px; }
/* v1.20：白色卡片边界收敛到 wrap，操作按钮不再悬浮在卡片外 */
.agv-card-wrap {
  display: flex; flex-direction: column;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border); border-radius: var(--zhiku-radius-lg);
  overflow: hidden;
  transition: border-color .15s ease, box-shadow .15s ease, transform .15s ease;
}
.agv-card-wrap:hover { border-color: var(--zhiku-brand-mid); box-shadow: var(--zhiku-shadow-2); transform: translateY(-2px); }
.agv-card-wrap.is-off .agv-card { opacity: 0.6; }
.agv-card {
  display: flex; flex-direction: column; gap: 10px; flex: 1;
  text-align: left; background: transparent;
  border: none; border-radius: 0;
  padding: 18px; font-family: inherit; cursor: pointer;
}
.agv-top { display: flex; align-items: center; gap: 11px; }
.agv-badge {
  width: 36px; height: 36px; flex-shrink: 0;
  border-radius: var(--zhiku-radius-md); background: var(--zhiku-brand-wash);
  color: var(--zhiku-brand-mid); display: flex; align-items: center; justify-content: center;
}
.agv-name { font-size: 15px; font-weight: 600; color: var(--zhiku-ink); flex: 1; min-width: 0; }
.agv-builtin, .agv-off {
  flex-shrink: 0; font-size: 10px; line-height: 1;
  padding: 3px 8px; border-radius: 999px;
  background: var(--zhiku-surface-2); color: var(--zhiku-ink-3);
}
.agv-off { color: #b45309; }
.agv-desc { margin: 0; font-size: 13px; line-height: 1.65; color: var(--zhiku-ink-2); flex: 1; }
.agv-caps { display: flex; flex-wrap: wrap; gap: 6px; min-height: 20px; }
.agv-cap {
  display: inline-flex; align-items: center; gap: 4px;
  font-size: 11px; color: var(--zhiku-ink-3);
  border: 1px solid var(--zhiku-border); border-radius: 999px; padding: 2px 9px;
}
.agv-cap.is-mode { color: var(--zhiku-brand-mid); border-color: var(--zhiku-brand-wash); background: var(--zhiku-brand-wash); }
.agv-cta { display: inline-flex; align-items: center; gap: 4px; font-size: 12.5px; font-weight: 500; color: var(--zhiku-brand-mid); }
.agv-acts { display: flex; gap: 6px; padding: 10px 18px 14px; border-top: 1px solid var(--zhiku-border); }
.agv-btn {
  font-size: 11.5px; color: var(--zhiku-ink-2); background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border); border-radius: var(--zhiku-radius-sm, 6px);
  padding: 4px 10px; cursor: pointer;
}
.agv-btn:hover { color: var(--zhiku-brand-mid); border-color: var(--zhiku-brand-mid); }
.agv-btn.is-danger { color: #b91c1c; }
.agv-btn.is-danger:hover { border-color: #b91c1c; }
.agv-btn.is-primary { color: #fff; background: var(--zhiku-brand-mid); border-color: var(--zhiku-brand-mid); }
.agv-btn.is-primary:hover { color: #fff; filter: brightness(1.05); }
.agv-btn:disabled { opacity: 0.55; cursor: default; }
/* ---- 对话框 ---- */
.agv-mask {
  position: fixed; inset: 0; z-index: 90;
  display: flex; align-items: center; justify-content: center;
  background: color-mix(in srgb, #0b1f17 45%, transparent);
}
.agv-dialog {
  width: min(900px, calc(100vw - 32px));
  height: min(680px, calc(100vh - 48px));
  display: flex; flex-direction: column;
  background: var(--zhiku-card); border-radius: var(--zhiku-radius-lg);
  box-shadow: var(--zhiku-shadow-2, 0 12px 32px rgb(0 0 0 / 18%));
  overflow: hidden;
}
.agv-dialog-head {
  display: flex; align-items: center; justify-content: space-between;
  font-size: 14px; font-weight: 600; color: var(--zhiku-ink);
  padding: 16px 20px; border-bottom: 1px solid var(--zhiku-border);
}
.agv-close {
  width: 28px; height: 28px; display: inline-flex; align-items: center; justify-content: center;
  background: transparent; border: none; border-radius: 6px;
  color: var(--zhiku-ink-3); cursor: pointer;
}
.agv-close:hover { background: var(--zhiku-surface-2); color: var(--zhiku-ink); }
/* v1.11：类型预设条（创建态，标题栏与表单之间） */
.agv-preset-bar {
  display: flex; align-items: center; gap: 10px;
  padding: 10px 20px; border-bottom: 1px solid var(--zhiku-border);
  background: var(--zhiku-surface-2);
}
.agv-preset-label { flex-shrink: 0; font-size: 12px; color: var(--zhiku-ink-2); }
.agv-preset-select {
  height: 30px; padding: 0 8px; max-width: 200px;
  border: 1px solid var(--zhiku-border); border-radius: 6px;
  background: var(--zhiku-card); font-family: inherit; font-size: 12.5px;
  color: var(--zhiku-ink); outline: none;
}
.agv-preset-select:focus { border-color: var(--zhiku-ring); }
.agv-preset-desc {
  flex: 1; min-width: 0; font-size: 11.5px; color: var(--zhiku-ink-3);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.agv-dialog-body { flex: 1; display: flex; min-height: 0; }
.agv-nav {
  width: 190px; flex-shrink: 0; padding: 14px 10px;
  border-right: 1px solid var(--zhiku-border);
  background: var(--zhiku-surface-2); overflow-y: auto;
}
.agv-nav-group + .agv-nav-group { margin-top: 14px; }
.agv-nav-title { font-size: 11px; color: var(--zhiku-ink-3); padding: 0 10px 6px; letter-spacing: .02em; }
.agv-nav-item {
  display: flex; align-items: center; gap: 8px; width: 100%;
  padding: 7px 10px; margin-bottom: 2px;
  font-family: inherit; font-size: 12.5px; color: var(--zhiku-ink-2);
  background: transparent; border: none; border-radius: 7px; cursor: pointer; text-align: left;
}
.agv-nav-item:hover { background: var(--zhiku-card); }
.agv-nav-item.on { background: var(--zhiku-card); color: var(--zhiku-brand-mid); font-weight: 500; box-shadow: 0 1px 2px rgb(0 0 0 / 4%); }
.agv-nav-dot { width: 5px; height: 5px; border-radius: 50%; background: var(--zhiku-brand-mid); margin-left: auto; }
.agv-panel { flex: 1; overflow-y: auto; padding: 22px 26px; }
.agv-sec { display: flex; flex-direction: column; gap: 14px; max-width: 560px; }
.agv-sec-head h3 { margin: 0 0 4px; font-size: 15px; font-weight: 600; color: var(--zhiku-ink); }
.agv-sec-head p { margin: 0 0 6px; font-size: 12px; color: var(--zhiku-ink-3); line-height: 1.6; }
.agv-field { display: flex; flex-direction: column; gap: 6px; font-size: 12px; color: var(--zhiku-ink-2); }
.agv-field em { color: #b91c1c; font-style: normal; }
.agv-field.is-disabled { opacity: 0.5; pointer-events: none; }
.agv-row-toggle.is-disabled { opacity: 0.55; }
.agv-input {
  font-family: inherit; font-size: 13px; color: var(--zhiku-ink);
  background: var(--zhiku-surface-2); border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-sm, 6px); padding: 8px 11px; outline: none;
  resize: vertical; width: 100%; box-sizing: border-box;
}
.agv-input:focus { border-color: var(--zhiku-brand-mid); background: var(--zhiku-card); }
.agv-input.is-narrow { width: 150px; }
.agv-hint { font-size: 11.5px; color: var(--zhiku-ink-3); line-height: 1.55; }
.agv-two { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.agv-seg { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.agv-seg-btn {
  display: flex; flex-direction: column; gap: 3px; text-align: left;
  padding: 10px 12px; font-family: inherit;
  background: var(--zhiku-surface-2); border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-md); cursor: pointer;
}
.agv-seg-btn b { font-size: 12.5px; color: var(--zhiku-ink); font-weight: 600; }
.agv-seg-btn small { font-size: 11px; color: var(--zhiku-ink-3); line-height: 1.5; }
.agv-seg-btn.on { border-color: var(--zhiku-brand-mid); background: var(--zhiku-brand-wash); }
.agv-seg-btn.on b { color: var(--zhiku-brand-mid); }
.agv-icons { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.agv-icon {
  width: 30px; height: 30px; display: inline-flex; align-items: center; justify-content: center;
  background: var(--zhiku-surface-2); border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-sm, 6px); color: var(--zhiku-ink-3); cursor: pointer;
}
.agv-icon.on { color: var(--zhiku-brand-mid); border-color: var(--zhiku-brand-mid); background: var(--zhiku-brand-wash); }
.agv-row-toggle {
  display: flex; align-items: center; justify-content: space-between; gap: 16px;
  padding: 12px 14px; background: var(--zhiku-surface-2);
  border: 1px solid var(--zhiku-border); border-radius: var(--zhiku-radius-md);
}
.agv-row-toggle b { display: block; font-size: 12.5px; color: var(--zhiku-ink); font-weight: 600; }
.agv-row-toggle small { display: block; font-size: 11.5px; color: var(--zhiku-ink-3); margin-top: 3px; line-height: 1.5; }
.agv-switch {
  width: 38px; height: 22px; flex-shrink: 0; position: relative;
  background: var(--zhiku-border); border: none; border-radius: 999px;
  cursor: pointer; transition: background .15s ease;
}
.agv-switch i {
  position: absolute; top: 3px; left: 3px; width: 16px; height: 16px;
  background: #fff; border-radius: 50%; transition: transform .15s ease;
  box-shadow: 0 1px 2px rgb(0 0 0 / 20%);
}
.agv-switch.on { background: var(--zhiku-brand-mid); }
.agv-switch.on i { transform: translateX(16px); }
.agv-switch.is-sm { width: 34px; height: 20px; }
.agv-switch.is-sm i { width: 14px; height: 14px; }
.agv-switch.is-sm.on i { transform: translateX(14px); }
.agv-bind-list {
  display: flex; flex-direction: column; gap: 4px; max-height: 210px; overflow-y: auto;
  background: var(--zhiku-surface-2); border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-sm, 6px); padding: 8px 10px;
}
.agv-bind { display: flex; align-items: center; gap: 8px; font-size: 12.5px; color: var(--zhiku-ink-2); cursor: pointer; }
.agv-bind input, .agv-check input { width: 14px; height: 14px; flex-shrink: 0; accent-color: var(--zhiku-brand-mid); }
.agv-bind-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.agv-bind-empty { font-size: 12px; color: var(--zhiku-ink-3); padding: 4px 0; }
.agv-check-list { display: flex; flex-direction: column; gap: 8px; }
.agv-check {
  display: flex; align-items: flex-start; gap: 10px;
  padding: 10px 12px; background: var(--zhiku-surface-2);
  border: 1px solid var(--zhiku-border); border-radius: var(--zhiku-radius-md); cursor: pointer;
}
.agv-check:has(input:checked) { border-color: var(--zhiku-brand-mid); background: var(--zhiku-brand-wash); }
.agv-check-body b { display: block; font-size: 12.5px; color: var(--zhiku-ink); font-weight: 600; }
.agv-check-body small { display: block; font-size: 11.5px; color: var(--zhiku-ink-3); margin-top: 2px; line-height: 1.5; }
.agv-mcp-pick { display: flex; flex-direction: column; gap: 6px; margin-bottom: 10px; }
.agv-mcp-svc {
  display: flex; align-items: center; gap: 8px; padding: 8px 10px;
  border: 1px solid var(--zhiku-border); border-radius: var(--zhiku-radius-md);
  font-size: 12.5px; cursor: pointer;
}
.agv-mcp-svc:hover { border-color: var(--zhiku-brand-mid); }
.agv-mcp-svc-name { color: var(--zhiku-ink); font-weight: 500; }
.agv-mcp-svc-meta { font-family: var(--zhiku-font-mono); font-size: 11px; color: var(--zhiku-ink-3); }
.agv-mcp.is-legacy { opacity: .75; }
.agv-mcp-legacy-tag {
  font-size: 10px; font-family: var(--zhiku-font-mono); color: var(--zhiku-state-warning, #b88230);
  border: 1px dashed var(--zhiku-border); border-radius: 5px; padding: 2px 6px;
}
.agv-mcp {
  display: flex; flex-direction: column; gap: 8px;
  padding: 12px; border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-md); background: var(--zhiku-surface-2);
}
.agv-mcp-head { display: flex; align-items: center; gap: 8px; }
.agv-mcp-head .agv-input:first-child { flex: 1; }
.agv-add-mini {
  display: inline-flex; align-items: center; gap: 5px; align-self: flex-start;
  font-size: 12px; color: var(--zhiku-brand-mid); background: transparent;
  border: 1px dashed var(--zhiku-brand-mid); border-radius: var(--zhiku-radius-sm, 6px);
  padding: 6px 12px; cursor: pointer;
}
.agv-note {
  font-size: 11.5px; color: var(--zhiku-ink-3); line-height: 1.65;
  background: var(--zhiku-surface-2); border-radius: var(--zhiku-radius-sm, 6px);
  padding: 10px 12px;
}
.agv-dialog-foot {
  display: flex; align-items: center; justify-content: space-between;
  padding: 13px 20px; border-top: 1px solid var(--zhiku-border);
}
.agv-foot-note { font-size: 11.5px; color: var(--zhiku-ink-3); }
.agv-foot-acts { display: flex; gap: 8px; margin-left: auto; }
@media (max-width: 720px) {
  .agv-dialog { height: calc(100vh - 24px); }
  .agv-nav { width: 150px; }
  .agv-two { grid-template-columns: 1fr; }
}
</style>
