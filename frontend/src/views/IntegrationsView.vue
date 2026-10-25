<template>
  <!-- 集成中心 v1.13：对齐 WeKnora integrations——MCP 服务注册中心 + 联网搜索提供商 -->
  <div class="ig-page">
    <PageHeader icon="plug" title="集成中心" sub="MCP 服务注册与联网搜索提供商，全局配置、智能体按引用接入">
      <template #actions>
        <button type="button" class="ig-add" @click="openMcpForm()">
          <AppIcon name="plus" :size="14" />
          <span>接入 MCP 服务</span>
        </button>
      </template>
    </PageHeader>

    <!-- Tab 分段 -->
    <div class="ig-tabs">
      <button type="button" class="ig-tab" :class="{ on: tab === 'mcp' }" @click="tab = 'mcp'">
        MCP 服务（{{ mcpRows.length }}）
      </button>
      <button type="button" class="ig-tab" :class="{ on: tab === 'search' }" @click="tab = 'search'">
        联网搜索（{{ searchRows.length }}）
      </button>
    </div>

    <!-- ===== MCP 服务 ===== -->
    <div v-if="tab === 'mcp'" class="ig-table-card">
      <div class="ig-thead">
        <div>名称</div>
        <div>传输</div>
        <div>最近测试</div>
        <div>工具</div>
        <div>启用</div>
        <div class="ig-col-action">操作</div>
      </div>
      <div v-for="m in mcpRows" :key="m.id" class="ig-row">
        <div class="ig-name" :title="m.description">
          <AppIcon name="plug" :size="14" class="ig-name-ic" />
          <span>{{ m.name }}</span>
        </div>
        <div class="ig-mono">{{ transportText(m.transport) }}</div>
        <div class="ig-mono">
          <template v-if="m.last_status">
            <span class="ig-badge" :class="'is-' + m.last_status">{{ m.last_status === 'ok' ? '正常' : '异常' }}</span>
            <span class="ig-time">{{ fmtTime(m.checked_at) }}</span>
          </template>
          <span v-else class="ig-muted">未测试</span>
        </div>
        <div class="ig-mono">{{ (m.tool_names || []).length || '—' }}</div>
        <div>
          <button type="button" role="switch" :aria-checked="!!m.enabled"
                  :class="['ig-switch', { on: m.enabled }]" @click="toggleMcp(m)"><i></i></button>
        </div>
        <div class="ig-actions">
          <a href="javascript:void(0)" class="ig-act is-primary" @click="checkMcp(m)">
            {{ checkingId === m.id ? '测试中…' : '连接测试' }}
          </a>
          <a href="javascript:void(0)" class="ig-act" @click="openMcpForm(m)">编辑</a>
          <a href="javascript:void(0)" class="ig-act is-danger" @click="delMcp(m)">删除</a>
        </div>
      </div>
      <div v-if="!mcpRows.length" class="ig-empty">
        还没有接入 MCP 服务——接入后智能体即可使用外部工具（如公告查询、企业系统 API）
      </div>
      <!-- 连接测试结果条 -->
      <div v-if="checkResult" class="ig-check-bar" :class="'is-' + checkResult.status">
        <template v-if="checkResult.status === 'ok'">
          连接成功，发现 {{ checkResult.tools.length }} 个工具：
          <span v-for="t in checkResult.tools" :key="t.name" class="ig-check-tool" :title="t.description">{{ t.name }}</span>
        </template>
        <template v-else>连接失败：{{ checkResult.error }}</template>
      </div>
    </div>

    <!-- ===== 联网搜索 ===== -->
    <div v-else class="ig-table-card">
      <div class="ig-thead">
        <div>名称</div>
        <div>提供商</div>
        <div>密钥</div>
        <div>最近测试</div>
        <div>默认</div>
        <div class="ig-col-action">操作</div>
      </div>
      <div v-for="p in searchRows" :key="p.id" class="ig-row">
        <div class="ig-name">
          <AppIcon name="globe" :size="14" class="ig-name-ic" />
          <span>{{ p.name }}</span>
        </div>
        <div class="ig-mono">{{ p.provider }}</div>
        <div><span class="ig-badge" :class="p.key_configured ? 'is-ok' : 'is-failed'">{{ p.key_configured ? '已配置' : '未配置' }}</span></div>
        <div class="ig-mono">
          <template v-if="p.last_status">
            <span class="ig-badge" :class="'is-' + p.last_status">{{ p.last_status === 'ok' ? '正常' : '异常' }}</span>
            <span class="ig-time">{{ fmtTime(p.checked_at) }}</span>
          </template>
          <span v-else class="ig-muted">未测试</span>
        </div>
        <div>
          <span v-if="p.is_default" class="ig-badge is-ok">默认</span>
          <a v-else href="javascript:void(0)" class="ig-act" @click="setDefault(p)">设为默认</a>
        </div>
        <div class="ig-actions">
          <a href="javascript:void(0)" class="ig-act is-primary" @click="testSearch(p)">
            {{ testingId === p.id ? '测试中…' : '测试连接' }}
          </a>
          <a href="javascript:void(0)" class="ig-act" @click="openSearchForm(p)">编辑</a>
          <a href="javascript:void(0)" class="ig-act is-danger" @click="delSearch(p)">删除</a>
        </div>
      </div>
      <div v-if="!searchRows.length" class="ig-empty">
        还没有联网搜索提供商——配置后智能体的联网检索将使用此处密钥（未配置时回退 TAVILY_API_KEY 环境变量）
      </div>
      <div v-if="searchResult" class="ig-check-bar" :class="'is-' + searchResult.status">
        {{ searchResult.status === 'ok' ? '连通性测试通过' : `测试失败：${searchResult.error || '未知错误'}` }}
      </div>
    </div>

    <!-- ===== MCP 服务新建/编辑对话框 ===== -->
    <div v-if="mcpFormOpen" class="ig-mask" @click.self="mcpFormOpen = false">
      <div class="ig-card">
        <div class="ig-card-title">{{ mcpEditing ? '编辑 MCP 服务' : '接入 MCP 服务' }}</div>
        <label class="ig-field"><span>名称</span>
          <input v-model.trim="mcpForm.name" class="ig-input" placeholder="如 公告查询服务" />
        </label>
        <label class="ig-field"><span>描述（可选）</span>
          <input v-model.trim="mcpForm.description" class="ig-input" placeholder="一句话说明用途" />
        </label>
        <div class="ig-field"><span>传输方式</span>
          <div class="ig-seg">
            <button type="button" class="ig-seg-btn" :class="{ on: mcpForm.transport === 'stdio' }"
                    @click="mcpForm.transport = 'stdio'">stdio（本地进程）</button>
            <button type="button" class="ig-seg-btn" :class="{ on: mcpForm.transport !== 'stdio' }"
                    @click="mcpForm.transport = 'streamable_http'">远程</button>
          </div>
        </div>
        <template v-if="mcpForm.transport === 'stdio'">
          <label class="ig-field"><span>启动命令</span>
            <input v-model.trim="mcpForm.command" class="ig-input" placeholder="如 python 或 uvx" />
          </label>
          <label class="ig-field"><span>启动参数（空格分隔）</span>
            <input v-model.trim="mcpForm.argsText" class="ig-input" placeholder="如 mcp_demo_server.py" />
          </label>
          <label class="ig-field"><span>环境变量（KEY=VALUE，每行一个，可选）</span>
            <textarea v-model="mcpForm.envText" class="ig-input ig-textarea" rows="2"
                      placeholder="API_KEY=sk-xxx"></textarea>
          </label>
        </template>
        <template v-else>
          <label class="ig-field"><span>服务 URL</span>
            <input v-model.trim="mcpForm.url" class="ig-input" placeholder="如 https://host/mcp" />
          </label>
        </template>
        <div class="ig-bar">
          <button type="button" class="ig-btn is-primary" :disabled="saving" @click="saveMcp">
            {{ saving ? '保存中…' : '保存' }}
          </button>
          <button type="button" class="ig-btn" @click="mcpFormOpen = false">取消</button>
        </div>
      </div>
    </div>

    <!-- ===== 搜索提供商新建/编辑对话框 ===== -->
    <div v-if="searchFormOpen" class="ig-mask" @click.self="searchFormOpen = false">
      <div class="ig-card">
        <div class="ig-card-title">{{ searchEditing ? '编辑搜索提供商' : '新增搜索提供商' }}</div>
        <label class="ig-field"><span>名称</span>
          <input v-model.trim="searchForm.name" class="ig-input" placeholder="如 Tavily 主账号" />
        </label>
        <label class="ig-field"><span>提供商类型</span>
          <select v-model="searchForm.provider" class="ig-input">
            <option v-for="t in types" :key="t.id" :value="t.id">{{ t.name }}{{ t.implemented ? '' : '（执行器预留）' }}</option>
          </select>
        </label>
        <label class="ig-field"><span>API Key{{ searchEditing ? '（留空 = 保留原值）' : '' }}</span>
          <input v-model.trim="searchForm.api_key" class="ig-input" type="password"
                 :placeholder="searchEditing ? '留空保留原 Key' : 'tvly-xxx'" />
        </label>
        <label class="ig-field"><span>Base URL</span>
          <input v-model.trim="searchForm.base_url" class="ig-input" placeholder="https://api.tavily.com" />
        </label>
        <div class="ig-bar">
          <button type="button" class="ig-btn is-primary" :disabled="saving" @click="saveSearch">
            {{ saving ? '保存中…' : '保存' }}
          </button>
          <button type="button" class="ig-btn" @click="searchFormOpen = false">取消</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api from '../api/client'
import AppIcon from '../components/AppIcon.vue'
import PageHeader from '../components/PageHeader.vue'

const tab = ref<'mcp' | 'search'>('mcp')
const mcpRows = ref<any[]>([])
const searchRows = ref<any[]>([])
const types = ref<any[]>([])
const saving = ref(false)
const checkingId = ref<number | null>(null)
const testingId = ref<number | null>(null)
const checkResult = ref<any | null>(null)
const searchResult = ref<any | null>(null)

// ===== MCP 服务 =====
const mcpFormOpen = ref(false)
const mcpEditing = ref<any | null>(null)
const mcpForm = ref<any>({})

const transportText = (t: string) =>
  t === 'stdio' ? 'stdio（本地）' : t === 'sse' ? 'SSE' : 'HTTP 流式'

function fmtTime(v?: string | null) {
  return v ? v.replace('T', ' ').slice(5, 16) : '—'
}

async function load() {
  try {
    const [m, s, t] = await Promise.all([
      api.get('/mcp-services'),
      api.get('/search-providers').catch(() => ({ data: [] })),
      api.get('/search-providers/types').catch(() => ({ data: { types: [] } })),
    ])
    mcpRows.value = m.data
    searchRows.value = s.data
    types.value = t.data.types || []
  } catch {
    /* 拦截器已提示 */
  }
}

function openMcpForm(m?: any) {
  mcpEditing.value = m || null
  checkResult.value = null
  mcpForm.value = m ? {
    name: m.name, description: m.description, transport: m.transport,
    command: m.command, argsText: (m.args || []).join(' '),
    url: m.url, envText: '', // 脱敏值不回填；留空 = 保留原 env_vars
  } : {
    name: '', description: '', transport: 'stdio',
    command: '', argsText: '', url: '', envText: '',
  }
  mcpFormOpen.value = true
}

function parseEnv(text: string): Record<string, string> {
  const out: Record<string, string> = {}
  for (const line of (text || '').split('\n')) {
    const i = line.indexOf('=')
    if (i > 0) out[line.slice(0, i).trim()] = line.slice(i + 1).trim()
  }
  return out
}

async function saveMcp() {
  saving.value = true
  try {
    const body: any = {
      name: mcpForm.value.name, description: mcpForm.value.description,
      transport: mcpForm.value.transport,
      command: mcpForm.value.transport === 'stdio' ? mcpForm.value.command : '',
      args: mcpForm.value.transport === 'stdio'
        ? mcpForm.value.argsText.split(/\s+/).filter(Boolean) : [],
      url: mcpForm.value.transport !== 'stdio' ? mcpForm.value.url : '',
      env_vars: mcpForm.value.transport === 'stdio' ? parseEnv(mcpForm.value.envText) : {},
      enabled: mcpEditing.value ? mcpEditing.value.enabled : true,
    }
    if (mcpEditing.value) {
      await api.patch(`/mcp-services/${mcpEditing.value.id}`, body)
    } else {
      await api.post('/mcp-services', body)
    }
    ElMessage.success(mcpEditing.value ? '已更新' : '已接入')
    mcpFormOpen.value = false
    load()
  } catch {
    /* 拦截器已提示 */
  } finally {
    saving.value = false
  }
}

async function toggleMcp(m: any) {
  try {
    await api.patch(`/mcp-services/${m.id}`, { ...m, enabled: !m.enabled })
    m.enabled = m.enabled ? 0 : 1
  } catch {
    /* 拦截器已提示 */
  }
}

async function checkMcp(m: any) {
  checkingId.value = m.id
  checkResult.value = null
  try {
    const { data } = await api.post(`/mcp-services/${m.id}/check`)
    checkResult.value = data
    if (data.status === 'ok') ElMessage.success(`连接成功，发现 ${data.tools.length} 个工具`)
    else ElMessage.error(`连接失败：${data.error}`)
    load()
  } catch {
    /* 拦截器已提示 */
  } finally {
    checkingId.value = null
  }
}

async function delMcp(m: any) {
  try {
    await ElMessageBox.confirm(
      `删除 MCP 服务「${m.name}」？被智能体引用时需先解绑。`, '删除确认', { type: 'warning' })
  } catch {
    return
  }
  await api.delete(`/mcp-services/${m.id}`)
  ElMessage.success('已删除')
  load()
}

// ===== 联网搜索 =====
const searchFormOpen = ref(false)
const searchEditing = ref<any | null>(null)
const searchForm = ref<any>({})

function openSearchForm(p?: any) {
  searchEditing.value = p || null
  searchResult.value = null
  searchForm.value = p ? {
    name: p.name, provider: p.provider, api_key: '', base_url: p.base_url,
  } : {
    name: '', provider: 'tavily', api_key: '', base_url: 'https://api.tavily.com',
  }
  searchFormOpen.value = true
}

async function saveSearch() {
  saving.value = true
  try {
    if (searchEditing.value) {
      await api.patch(`/search-providers/${searchEditing.value.id}`, searchForm.value)
    } else {
      await api.post('/search-providers', searchForm.value)
    }
    ElMessage.success(searchEditing.value ? '已更新' : '已新增')
    searchFormOpen.value = false
    load()
  } catch {
    /* 拦截器已提示 */
  } finally {
    saving.value = false
  }
}

async function setDefault(p: any) {
  try {
    await api.post(`/search-providers/${p.id}/default`)
    ElMessage.success(`已设为默认：${p.name}`)
    load()
  } catch {
    /* 拦截器已提示 */
  }
}

async function testSearch(p: any) {
  testingId.value = p.id
  searchResult.value = null
  try {
    const { data } = await api.post(`/search-providers/${p.id}/test`)
    searchResult.value = data
    if (data.status === 'ok') ElMessage.success('连通性测试通过')
    else ElMessage.error(`测试失败：${data.error}`)
    load()
  } catch {
    /* 拦截器已提示 */
  } finally {
    testingId.value = null
  }
}

async function delSearch(p: any) {
  try {
    await ElMessageBox.confirm(`删除搜索提供商「${p.name}」？`, '删除确认', { type: 'warning' })
  } catch {
    return
  }
  await api.delete(`/search-providers/${p.id}`)
  ElMessage.success('已删除')
  load()
}

onMounted(load)
</script>

<style scoped>
.ig-page { max-width: 1120px; margin: 0 auto; width: 100%; padding: 0 28px 28px; }

.ig-add {
  display: inline-flex; align-items: center; gap: 6px;
  background: var(--zhiku-brand-mid); color: var(--zhiku-primary-foreground);
  font-family: inherit; font-size: 13px; font-weight: 600;
  border: none; padding: 9px 18px; border-radius: var(--zhiku-radius-md); cursor: pointer;
}
.ig-add:hover { background: var(--zhiku-brand-deep); }

.ig-tabs { display: inline-flex; gap: 2px; height: 38px; padding: 3px; margin-bottom: 14px; background: var(--zhiku-card); border: 1px solid var(--zhiku-border); border-radius: var(--zhiku-radius-md); }
.ig-tab {
  height: 30px; padding: 0 16px; border: none; background: transparent;
  border-radius: 7px; font-family: inherit; font-size: 12.5px;
  color: var(--zhiku-ink-2); cursor: pointer;
}
.ig-tab.on { background: var(--zhiku-brand-wash, #ecfdf5); color: var(--zhiku-brand-mid); font-weight: 500; }

.ig-table-card {
  background: var(--zhiku-card); border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg); overflow: hidden;
  box-shadow: var(--zhiku-shadow-1); font-variant-numeric: tabular-nums;
}
.ig-thead, .ig-row {
  display: grid; grid-template-columns: 1fr 120px 170px 60px 80px 210px;
  align-items: center; padding: 0 16px;
}
.ig-thead { padding-top: 10px; padding-bottom: 10px; background: var(--zhiku-surface-2); font-size: 12px; color: var(--zhiku-ink-2); }
.ig-row { height: 52px; border-top: 1px solid var(--zhiku-border); font-size: 13px; }
.ig-row:hover { background: var(--zhiku-surface-2); }
.ig-name { display: flex; align-items: center; gap: 8px; min-width: 0; color: var(--zhiku-ink); }
.ig-name span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ig-name-ic { color: var(--zhiku-brand-mid); flex-shrink: 0; }
.ig-mono { font-family: var(--zhiku-font-mono); font-size: 12px; color: var(--zhiku-ink-2); }
.ig-time { margin-left: 6px; font-size: 11px; color: var(--zhiku-ink-3); }
.ig-muted { color: var(--zhiku-ink-3); }
.ig-badge {
  display: inline-block; font-family: var(--zhiku-font-mono); font-size: 10px;
  line-height: 1; padding: 2px 8px; border-radius: 999px;
  background: var(--zhiku-surface-2); color: var(--zhiku-ink-2);
}
.ig-badge.is-ok { background: var(--zhiku-brand-wash, #ecfdf5); color: var(--zhiku-brand-mid); }
.ig-badge.is-failed { background: var(--zhiku-state-error-bg, #fdecea); color: var(--zhiku-state-error); }
.ig-switch {
  width: 34px; height: 19px; border: none; border-radius: 999px; position: relative;
  background: var(--zhiku-border); cursor: pointer; transition: background .15s;
}
.ig-switch i {
  position: absolute; top: 2px; left: 2px; width: 15px; height: 15px;
  border-radius: 50%; background: var(--zhiku-card);
  box-shadow: 0 1px 2px rgba(0, 0, 0, .15); transition: transform .15s;
}
.ig-switch.on { background: var(--zhiku-brand-mid); }
.ig-switch.on i { transform: translateX(15px); }
.ig-actions { display: flex; justify-content: flex-end; gap: 10px; }
.ig-col-action { text-align: right; }
.ig-act { font-size: 12px; color: var(--zhiku-ink-2); text-decoration: none; }
.ig-act:hover { text-decoration: underline; }
.ig-act.is-primary { color: var(--zhiku-brand-mid); }
.ig-act.is-danger { color: var(--zhiku-state-error); }
.ig-empty { padding: 36px 16px; text-align: center; font-size: 13px; color: var(--zhiku-ink-3); }

.ig-check-bar {
  padding: 10px 16px; border-top: 1px solid var(--zhiku-border);
  font-size: 12.5px; display: flex; align-items: center; flex-wrap: wrap; gap: 6px;
}
.ig-check-bar.is-ok { background: var(--zhiku-brand-wash, #ecfdf5); color: var(--zhiku-brand-mid); }
.ig-check-bar.is-failed { background: var(--zhiku-state-error-bg, #fdecea); color: var(--zhiku-state-error); }
.ig-check-tool {
  font-family: var(--zhiku-font-mono); font-size: 11px;
  padding: 2px 8px; border-radius: 999px; background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border); color: var(--zhiku-ink-2);
}

.ig-mask {
  position: fixed; inset: 0; z-index: 3000;
  background: rgba(20, 26, 23, .4);
  display: flex; align-items: center; justify-content: center;
}
.ig-card {
  width: 480px; background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border); border-radius: var(--zhiku-radius-lg);
  box-shadow: var(--zhiku-shadow-2); padding: 18px;
  max-height: 86vh; overflow-y: auto;
}
.ig-card-title { font-size: 13.5px; font-weight: 600; color: var(--zhiku-ink); margin-bottom: 14px; }
.ig-field { display: flex; flex-direction: column; gap: 6px; margin-bottom: 12px; font-size: 12px; color: var(--zhiku-ink-2); }
.ig-input {
  height: 36px; padding: 0 10px; border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-md); background: var(--zhiku-card);
  font-family: inherit; font-size: 13px; color: var(--zhiku-ink); outline: none; width: 100%;
  box-sizing: border-box;
}
.ig-input:focus { border-color: var(--zhiku-ring); }
textarea.ig-textarea { height: auto; padding: 8px 10px; resize: vertical; line-height: 1.6; font-family: var(--zhiku-font-mono); font-size: 12px; }
.ig-seg { display: inline-flex; gap: 2px; height: 34px; padding: 3px; background: var(--zhiku-surface-2); border-radius: var(--zhiku-radius-md); }
.ig-seg-btn {
  height: 28px; padding: 0 14px; border: none; background: transparent;
  border-radius: 6px; font-family: inherit; font-size: 12.5px;
  color: var(--zhiku-ink-2); cursor: pointer;
}
.ig-seg-btn.on { background: var(--zhiku-card); color: var(--zhiku-ink); font-weight: 500; }
.ig-bar { display: flex; gap: 8px; margin-top: 16px; }
.ig-btn {
  border: 1px solid var(--zhiku-border); background: var(--zhiku-card);
  border-radius: 7px; padding: 8px 16px; font-family: inherit; font-size: 12.5px;
  color: var(--zhiku-ink-2); cursor: pointer;
}
.ig-btn.is-primary {
  background: var(--zhiku-brand-mid); border-color: var(--zhiku-brand-mid);
  color: var(--zhiku-primary-foreground);
}
.ig-btn:disabled { opacity: .6; cursor: not-allowed; }
</style>
