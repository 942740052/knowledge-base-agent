<template>
  <!-- 知识库 v1.15：WeKnora UI 复刻——大标题行（搜索/排序/主按钮）+ 卡片网格 + 数据带 + 使用指引 -->
  <div class="kb-page">
    <!-- ===== WeKnora 式页头：大标题 + 右侧操作 ===== -->
    <div class="kb-head">
      <div class="kb-head-left">
        <h1 class="kb-title"><AppIcon name="library" :size="22" class="kb-title-ic" /> 知识库</h1>
        <p class="kb-sub">管理和组织您的知识库，支持文档解析与智能问答</p>
      </div>
      <div class="kb-head-actions">
        <div class="kb-search">
          <AppIcon name="search" :size="14" class="kb-search-ic" />
          <input v-model.trim="search" type="text" placeholder="搜索">
        </div>
        <div class="kb-sort">
          <select v-model="sortBy" class="kb-sort-select" aria-label="排序">
            <option value="updated">排序 · 最近更新</option>
            <option value="chunks">排序 · 切块最多</option>
            <option value="name">排序 · 名称</option>
          </select>
        </div>
        <button v-if="isAdmin" type="button" class="kb-cta" @click="openUpload">
          <AppIcon name="upload" :size="14" /> 上传文档
        </button>
        <button v-else type="button" class="kb-cta" @click="goAsk">
          <AppIcon name="message-square" :size="14" /> 去提问
        </button>
      </div>
    </div>

    <!-- ===== v1.17 知识库卡片行（admin 管理 / 全员浏览） ===== -->
    <section v-if="kbs.length" class="kb-kbrow">
      <div class="kb-kbrow-head">
        <span class="kb-kbrow-title">知识库（{{ kbs.length }}）</span>
        <button v-if="isAdmin" type="button" class="kb-cta is-ghost" @click="openKbForm()">
          <AppIcon name="plus" :size="13" /> 新建知识库
        </button>
      </div>
      <div class="kb-kb-grid">
        <button
          v-for="kb in kbs" :key="kb.id" type="button"
          class="kb-kb-card" :class="{ 'is-active': kbFilter === kb.id, 'is-off': !kb.enabled }"
          @click="toggleKbFilter(kb.id)"
        >
          <span class="kb-kb-name">{{ kb.name }}</span>
          <span class="kb-kb-type" :class="'is-' + kb.kb_type">{{ kb.kb_type === 'faq' ? 'FAQ' : '文档' }}</span>
          <span v-if="!kb.enabled" class="kb-kb-off">已停用</span>
          <span class="kb-kb-meta" title="该知识库的分块大小 / 分块重叠字符数">分块 {{ kb.chunk_size }} / 重叠 {{ kb.chunk_overlap }}</span>
          <span v-if="isAdmin && kb.id !== 1" class="kb-kb-del" title="删除知识库"
                @click.stop="delKb(kb)">×</span>
        </button>
      </div>
    </section>

    <!-- ===== 文档卡片网格（WeKnora KB 卡风格） ===== -->
    <!-- v1.20.3（V-02）：请求未返回时用加载态，先渲染骨架而非「暂无文档 / 0 篇」 -->
    <div v-if="loading" class="kb-loading" aria-label="正在加载知识库文档" aria-busy="true">
      <article v-for="n in 3" :key="n" class="kb-skel-card">
        <div class="kb-skel-line is-wide"></div>
        <div class="kb-skel-line"></div>
        <div class="kb-skel-line is-short"></div>
      </article>
    </div>
    <div v-else class="kb-grid">
      <article v-for="d in filtered" :key="d.source" class="kb-card" @click="goDetail()">
        <div class="kb-card-top">
          <span class="kb-card-ic"><AppIcon :name="fileIcon(d.source)" :size="18" /></span>
          <span class="kb-card-name" :title="baseName(d.source)">{{ baseName(d.source) }}</span>
        </div>
        <p class="kb-card-desc">{{ firstSection(d.sections) }}</p>
        <div class="kb-card-meta">
          <span>{{ d.chunks }} 块</span>
          <span>{{ (d.sections || []).length }} 节</span>
          <span class="kb-card-pct" title="该文档切片数占本页最大切片数的比例（非索引进度）">切片占比 {{ d.pct }}%</span>
        </div>
        <div class="kb-card-bar" aria-hidden="true"><span class="kb-card-fill" :style="{ width: d.pct + '%' }"></span></div>
      </article>
    </div>
    <!-- WeKnora 式空态 -->
    <div v-if="!loading && !filtered.length" class="kb-empty">
      <div class="kb-empty-ic"><AppIcon name="library" :size="30" /></div>
      <div class="kb-empty-title">{{ search ? '没有匹配的文档' : '暂无文档' }}</div>
      <div class="kb-empty-desc">{{ search ? '换个关键词试试' : (isAdmin ? '点击右上角「上传文档」添加第一个文档' : '管理员上传文档后将在此显示') }}</div>
      <button v-if="isAdmin && !search" type="button" class="kb-cta" @click="openUpload">
        <AppIcon name="upload" :size="14" /> 上传文档
      </button>
    </div>

    <!-- ===== 数据带（保留信息价值，视觉随令牌） ===== -->
    <section class="kb-stats" aria-label="知识库规模">
      <div class="kb-stat">
        <div class="kb-stat-num">{{ loading ? '—' : statDocs }}<span v-if="!loading" class="kb-stat-unit">篇</span></div>
        <div class="kb-stat-label">文档</div>
      </div>
      <div class="kb-stat-sep" role="presentation"></div>
      <div class="kb-stat">
        <div class="kb-stat-num">{{ loading ? '—' : statChunks }}<span v-if="!loading" class="kb-stat-unit">块</span></div>
        <div class="kb-stat-label">切块</div>
      </div>
      <div class="kb-stat-sep" role="presentation"></div>
      <div class="kb-stat">
        <div class="kb-stat-num">{{ loading ? '—' : statSections }}<span v-if="!loading" class="kb-stat-unit">节</span></div>
        <div class="kb-stat-label">内容节</div>
      </div>
    </section>

    <!-- ===== 使用指引（保留） ===== -->
    <section class="kb-guide" aria-label="使用指引">
      <h2 class="kb-section-title">使用指引</h2>
      <ul class="kb-guide-list">
        <li class="kb-guide-item">
          <AppIcon name="circle-help" :size="16" class="kb-guide-ic" />
          <div class="kb-guide-body">
            <div class="kb-guide-title">怎么问效果最好</div>
            <div class="kb-guide-desc">直接描述问题，回答会附 [n] 引用</div>
          </div>
        </li>
        <li class="kb-guide-item">
          <AppIcon name="file-text" :size="16" class="kb-guide-ic" />
          <div class="kb-guide-body">
            <div class="kb-guide-title">支持的文档</div>
            <div class="kb-guide-desc">PDF / Markdown / Word / TXT</div>
          </div>
        </li>
        <li class="kb-guide-item">
          <AppIcon name="sliders-horizontal" :size="16" class="kb-guide-ic" />
          <div class="kb-guide-body">
            <div class="kb-guide-title">检索策略</div>
            <div class="kb-guide-desc">混合检索 + 阈值过滤，管理员可调</div>
          </div>
        </li>
        <li class="kb-guide-item">
          <AppIcon name="shield-check" :size="16" class="kb-guide-ic" />
          <div class="kb-guide-body">
            <div class="kb-guide-title">权限说明</div>
            <div class="kb-guide-desc">按用户与发布状态控制可见范围</div>
          </div>
        </li>
      </ul>
    </section>
      <!-- ===== 上传文档对话框（v1.20：就地入库，不再跳文档管理页） ===== -->
    <div v-if="uploadOpen" class="kb-mask" @click.self="uploadOpen = false">
      <div class="kb-dlg">
        <div class="kb-dlg-title">上传文档</div>
        <div class="kb-dlg-field"><span>目标知识库</span>
          <select v-model.number="uploadKbId" class="kb-dlg-input">
            <option :value="0">默认知识库</option>
            <option v-for="kb in kbs.filter(k => k.enabled)" :key="kb.id" :value="kb.id">{{ kb.name }}</option>
          </select>
        </div>
        <div class="kb-dlg-hint">支持 PDF / Markdown / Word / TXT；入库后自动分块并建立向量索引。</div>
        <div class="kb-dlg-bar">
          <el-upload
            accept=".md,.txt,.pdf,.docx"
            :auto-upload="false" :show-file-list="false" :on-change="onUpload"
          >
            <button type="button" class="kb-cta" :disabled="uploading">
              <AppIcon name="upload" :size="14" /> {{ uploading ? '入库中…' : '选择文件并上传' }}
            </button>
          </el-upload>
          <button type="button" class="kb-dlg-cancel" @click="uploadOpen = false">取消</button>
        </div>
      </div>
    </div>
      <!-- ===== 新建知识库对话框（WeKnora 基本信息 + 分块设置） ===== -->
    <div v-if="kbFormOpen" class="kb-mask" @click.self="kbFormOpen = false">
      <div class="kb-dlg">
        <div class="kb-dlg-title">新建知识库</div>
        <label class="kb-dlg-field"><span>名称</span>
          <input v-model.trim="kbForm.name" class="kb-dlg-input" placeholder="如 FAQ 常见问题库" />
        </label>
        <label class="kb-dlg-field"><span>描述（可选）</span>
          <input v-model.trim="kbForm.description" class="kb-dlg-input" placeholder="一句话说明用途" />
        </label>
        <div class="kb-dlg-field"><span>知识库类型</span>
          <div class="kb-dlg-seg">
            <button type="button" class="kb-dlg-seg-btn" :class="{ on: kbForm.kb_type === 'document' }"
                    @click="kbForm.kb_type = 'document'">文档</button>
            <button type="button" class="kb-dlg-seg-btn" :class="{ on: kbForm.kb_type === 'faq' }"
                    @click="kbForm.kb_type = 'faq'">问答</button>
          </div>
          <div class="kb-dlg-hint">文档型支持文件解析与分块；FAQ 型适合问答对数据。</div>
        </div>
        <div class="kb-dlg-row2">
          <label class="kb-dlg-field"><span>切块大小</span>
            <input v-model.number="kbForm.chunk_size" type="number" min="100" max="4000" class="kb-dlg-input" />
          </label>
          <label class="kb-dlg-field"><span>切块重叠</span>
            <input v-model.number="kbForm.chunk_overlap" type="number" min="0" max="1000" class="kb-dlg-input" />
          </label>
        </div>
        <div class="kb-dlg-bar">
          <button type="button" class="kb-cta" :disabled="kbSaving" @click="saveKb">
            {{ kbSaving ? '创建中…' : '创建知识库' }}
          </button>
          <button type="button" class="kb-dlg-cancel" @click="kbFormOpen = false">取消</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useRouter } from 'vue-router'
import api from '../api/client'
import AppIcon from '../components/AppIcon.vue'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const router = useRouter()
const isAdmin = auth.isAdmin
interface DocRow { source: string; chunks: number; sections: string[]; pct: number }

const docs = ref<DocRow[]>([])
// v1.20.3（V-02）：区分「请求未返回」与「确实为空」，杜绝首帧 0 条闪烁
const loading = ref(true)
// v1.17 多知识库
const kbs = ref<any[]>([])
const kbFilter = ref<number | null>(null)
const kbFormOpen = ref(false)
const kbSaving = ref(false)
const kbForm = ref<any>({
  name: '', description: '', kb_type: 'document', chunk_size: 600, chunk_overlap: 100,
})

function openKbForm() {
  kbForm.value = { name: '', description: '', kb_type: 'document', chunk_size: 600, chunk_overlap: 100 }
  kbFormOpen.value = true
}

async function saveKb() {
  if (!kbForm.value.name) return
  kbSaving.value = true
  try {
    // collection_name 由名称生成（拼音不可靠，用 kb_<id 前缀随机>——后端要求唯一；
    // 前端按名称生成安全 slug，冲突时后端 400 提示）
    const slug = 'kb_' + (kbForm.value.name.replace(/[^a-zA-Z0-9_-]/g, '') ||
      Math.random().toString(36).slice(2, 8)) + '_' + Math.random().toString(36).slice(2, 6)
    await api.post('/kbs', { ...kbForm.value, collection_name: slug })
    kbFormOpen.value = false
    await loadKbs()
  } catch {
    /* 拦截器已提示 */
  } finally {
    kbSaving.value = false
  }
}

async function delKb(kb: any) {
  try {
    await ElMessageBox.confirm(`删除知识库「${kb.name}」？库内需先清空文档。`, '删除确认', { type: 'warning' })
  } catch { return }
  try {
    await api.delete(`/kbs/${kb.id}`)
    if (kbFilter.value === kb.id) kbFilter.value = null
    await loadKbs()
  } catch {
    /* 拦截器已提示（含「还有文档」400） */
  }
}

function toggleKbFilter(id: number) {
  kbFilter.value = kbFilter.value === id ? null : id
  loadDocs()
}

async function loadKbs() {
  // v1.19.3：知识库注册表是管理员接口——员工不再发起调用（此前每次进页
  // 都弹一次「权限不足」，而 KB 筛选行本就 v-if="kbs.length" 对员工隐藏）
  if (!auth.isAdmin) { kbs.value = []; return }
  try {
    const { data } = await api.get('/kbs')
    kbs.value = data
  } catch {
    kbs.value = []  // 非 admin 403 → 隐藏 KB 行（仅 admin 管理）
  }
}
const search = ref('')
const sortBy = ref<'updated' | 'chunks' | 'name'>('updated')

function baseName(p: string) {
  const i = Math.max(p.lastIndexOf('/'), p.lastIndexOf('\\'))
  return i >= 0 ? p.slice(i + 1) : p
}
function firstSection(sections: string[]) {
  return sections?.length ? sections[0] : '通用内容'
}
function fileIcon(source: string) {
  const ext = source.split('.').pop()?.toLowerCase() || ''
  if (ext === 'pdf') return 'file-text'
  if (ext === 'csv') return 'table'
  return 'file-text'
}

const filtered = computed(() => {
  let rows = [...docs.value]
  if (search.value) {
    rows = rows.filter((d) => baseName(d.source).toLowerCase().includes(search.value.toLowerCase()))
  }
  if (sortBy.value === 'chunks') rows.sort((a, b) => b.chunks - a.chunks)
  else if (sortBy.value === 'name') rows.sort((a, b) => baseName(a.source).localeCompare(baseName(b.source)))
  // updated = 后端默认顺序（indexed_at 倒序），不重排
  return rows
})

// v1.20：上传文档就地弹框入库（复用 el-upload + POST /api/docs），不再跳文档管理页
const uploadOpen = ref(false)
const uploading = ref(false)
const uploadKbId = ref(0)

function openUpload() {
  uploadKbId.value = kbFilter.value ?? 0
  uploadOpen.value = true
}

async function onUpload(file: any) {
  uploading.value = true
  try {
    const fd = new FormData()
    fd.append('file', file.raw)
    if (uploadKbId.value) fd.append('kb_id', String(uploadKbId.value))
    const { data } = await api.post('/docs', fd, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    ElMessage.success(`入库完成：新增 ${data.added} 块`)
    uploadOpen.value = false
    await loadDocs()
  } catch {
    /* 拦截器已提示 */
  } finally {
    uploading.value = false
  }
}
function goAsk() {
  router.push('/')
}
function goDetail() {
  // admin 进文档管理并定位；employee 无详情页则保持概览
  if (isAdmin) router.push('/admin/docs')
}

const statDocs = computed(() => docs.value.length)
const statChunks = computed(() => docs.value.reduce((a, d) => a + d.chunks, 0))
const statSections = computed(() => docs.value.reduce((a, d) => a + (d.sections?.length || 0), 0))

async function loadDocs() {
  loading.value = true
  try {
    const { data } = await api.get('/docs', kbFilter.value ? { params: { kb_id: kbFilter.value } } : {})
    const max = Math.max(1, ...data.map((d: any) => d.chunks || 0))
    docs.value = data.map((d: any) => ({
      source: d.source,
      chunks: d.chunks || 0,
      sections: d.sections || [],
      pct: Math.round(((d.chunks || 0) / max) * 100),
    }))
  } catch {
    docs.value = []
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  await loadKbs()
  await loadDocs()
})
</script>

<style scoped>
.kb-page {
  max-width: 1120px;
  margin: 0 auto;
  width: 100%;
  padding: 0 28px 28px;
  display: flex;
  flex-direction: column;
  gap: 22px;
}

/* ---- v1.17 知识库卡片行 ---- */
.kb-kbrow { display: flex; flex-direction: column; gap: 10px; }
.kb-kbrow-head { display: flex; align-items: center; justify-content: space-between; }
.kb-kbrow-title { font-size: 13px; font-weight: 600; color: var(--zhiku-ink-2); }
.kb-kb-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 10px; }
.kb-kb-card {
  position: relative;
  display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
  background: var(--zhiku-card); border: 1px solid var(--zhiku-border);
  border-radius: 10px; padding: 12px 14px;
  font-family: inherit; cursor: pointer; text-align: left;
  transition: border-color .15s, box-shadow .15s;
}
.kb-kb-card:hover { border-color: var(--zhiku-primary); }
.kb-kb-card.is-active { border-color: var(--zhiku-primary); background: var(--zhiku-brand-wash); }
.kb-kb-card.is-off { opacity: .6; }
.kb-kb-name { font-size: 13px; font-weight: 600; color: var(--zhiku-ink); }
.kb-kb-type {
  font-family: var(--zhiku-font-mono); font-size: 10px;
  border-radius: 999px; padding: 2px 8px;
}
.kb-kb-type.is-document { background: var(--zhiku-brand-wash); color: var(--zhiku-brand-mid); }
.kb-kb-type.is-faq { background: #fdf3e3; color: var(--zhiku-state-warning); }
.kb-kb-off { font-size: 10.5px; color: var(--zhiku-state-error); }
.kb-kb-meta { font-family: var(--zhiku-font-mono); font-size: 10px; color: var(--zhiku-ink-3); margin-left: auto; }
.kb-kb-del {
  position: absolute; top: 4px; right: 8px;
  border: none; background: transparent; color: var(--zhiku-ink-3);
  font-size: 14px; cursor: pointer; line-height: 1;
}
.kb-kb-del:hover { color: var(--zhiku-state-error); }

/* ---- 新建知识库对话框 ---- */
.kb-mask {
  position: fixed; inset: 0; z-index: 3000;
  background: rgba(20, 26, 23, .4);
  display: flex; align-items: center; justify-content: center;
}
.kb-dlg {
  width: 460px; background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border); border-radius: 14px;
  box-shadow: var(--zhiku-shadow-2); padding: 20px;
}
.kb-dlg-title { font-size: 15px; font-weight: 700; color: var(--zhiku-ink); margin-bottom: 14px; }
.kb-dlg-field { display: flex; flex-direction: column; gap: 6px; margin-bottom: 12px; font-size: 12px; color: var(--zhiku-ink-2); }
.kb-dlg-input {
  height: 36px; padding: 0 10px; border: 1px solid var(--zhiku-border);
  border-radius: 8px; background: var(--zhiku-card);
  font-family: inherit; font-size: 13px; color: var(--zhiku-ink); outline: none;
  box-sizing: border-box; width: 100%;
}
.kb-dlg-input:focus { border-color: var(--zhiku-ring); }
.kb-dlg-seg { display: inline-flex; gap: 2px; height: 34px; padding: 3px; background: var(--zhiku-surface-2); border-radius: 8px; }
.kb-dlg-seg-btn {
  height: 28px; padding: 0 16px; border: none; background: transparent;
  border-radius: 6px; font-family: inherit; font-size: 12.5px;
  color: var(--zhiku-ink-2); cursor: pointer;
}
.kb-dlg-seg-btn.on { background: var(--zhiku-card); color: var(--zhiku-ink); font-weight: 500; }
.kb-dlg-hint { font-size: 11px; color: var(--zhiku-ink-3); }
.kb-dlg-row2 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.kb-dlg-bar { display: flex; gap: 8px; margin-top: 16px; }
.kb-dlg-cancel {
  border: 1px solid var(--zhiku-border); background: var(--zhiku-card);
  border-radius: 8px; padding: 8px 16px; font-family: inherit;
  font-size: 12.5px; color: var(--zhiku-ink-2); cursor: pointer;
}

/* ---- WeKnora 式页头 ---- */
.kb-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; flex-wrap: wrap; }
.kb-head-left { min-width: 0; }
.kb-title {
  display: flex; align-items: center; gap: 8px;
  margin: 0 0 4px; font-size: 22px; font-weight: 700; color: var(--zhiku-ink);
}
.kb-title-ic { color: var(--zhiku-primary); }
.kb-sub { margin: 0; font-size: 13px; color: var(--zhiku-ink-2); }
.kb-head-actions { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.kb-search {
  display: flex; align-items: center; gap: 8px; width: 200px; height: 36px;
  padding: 0 12px; background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border); border-radius: 8px; cursor: text;
}
.kb-search:focus-within { border-color: var(--zhiku-ring); }
.kb-search-ic { color: var(--zhiku-ink-3); flex-shrink: 0; }
.kb-search input { flex: 1; min-width: 0; border: 0; outline: 0; background: transparent; font-family: inherit; font-size: 13px; color: var(--zhiku-ink); }
.kb-sort-select {
  height: 36px; padding: 0 10px; border: 1px solid var(--zhiku-border);
  border-radius: 8px; background: var(--zhiku-card); font-family: inherit;
  font-size: 12.5px; color: var(--zhiku-ink-2); outline: none; cursor: pointer;
}
.kb-cta {
  display: inline-flex; align-items: center; gap: 6px;
  background: var(--zhiku-primary); color: var(--zhiku-primary-foreground);
  font-family: inherit; font-size: 13px; font-weight: 600;
  border: none; padding: 9px 16px; border-radius: 8px; cursor: pointer;
}
.kb-cta:hover { background: var(--zhiku-brand-deep); }
/* 次按钮：新建知识库（v1.20 与上传文档分主次，避免双主按钮竞争） */
.kb-cta.is-ghost {
  background: var(--zhiku-card);
  color: var(--zhiku-ink-2);
  border: 1px solid var(--zhiku-border);
  font-weight: 500;
}
.kb-cta.is-ghost:hover {
  background: var(--zhiku-surface-2);
  border-color: var(--zhiku-brand-mid);
  color: var(--zhiku-brand-mid);
}

/* ---- 文档卡片网格（WeKnora KB 卡风格） ---- */
.kb-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 14px;
}
/* v1.20.3（V-02）：首帧加载骨架（数据返回前不渲染空态与 0 值统计） */
.kb-loading {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 14px;
}
.kb-skel-card {
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: 12px;
  padding: 16px;
  display: flex; flex-direction: column; gap: 10px;
  cursor: default; pointer-events: none;
}
.kb-skel-line {
  height: 10px; border-radius: 6px;
  background: linear-gradient(90deg, var(--zhiku-border) 25%, var(--zhiku-card) 50%, var(--zhiku-border) 75%);
  background-size: 200% 100%;
  animation: kb-skel 1.2s ease-in-out infinite;
}
.kb-skel-line.is-wide { width: 62%; height: 14px; }
.kb-skel-line.is-short { width: 38%; }
@keyframes kb-skel {
  0% { background-position: 200% 0; }
  100% { background-position: -200% 0; }
}
.kb-card {
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: 12px;
  padding: 16px;
  cursor: pointer;
  display: flex; flex-direction: column; gap: 10px;
  transition: transform .15s var(--ease), box-shadow .15s var(--ease), border-color .15s;
}
.kb-card:hover {
  transform: translateY(-2px);
  border-color: var(--zhiku-primary);
  box-shadow: 0 10px 28px -14px rgba(0, 0, 0, .16);
}
.kb-card-top { display: flex; align-items: center; gap: 10px; min-width: 0; }
.kb-card-ic {
  width: 36px; height: 36px; flex-shrink: 0;
  border-radius: 9px; background: var(--zhiku-brand-wash);
  color: var(--zhiku-brand-mid);
  display: inline-flex; align-items: center; justify-content: center;
}
.kb-card-name {
  min-width: 0; font-size: 14px; font-weight: 600; color: var(--zhiku-ink);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.kb-card-desc {
  margin: 0; font-size: 12px; line-height: 1.6; color: var(--zhiku-ink-2);
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical;
  overflow: hidden; min-height: 38px;
}
.kb-card-meta {
  display: flex; gap: 12px;
  font-family: var(--zhiku-font-mono); font-size: 11px; color: var(--zhiku-ink-3);
}
.kb-card-pct { margin-left: auto; }
/* 切片占比条（v1.20 弱化为相对量提示，避免被误读为索引进度） */
.kb-card-bar { height: 3px; border-radius: 999px; background: var(--zhiku-surface-2); overflow: hidden; }
.kb-card-fill { display: block; height: 100%; border-radius: inherit; background: var(--zhiku-brand-mid); opacity: .4; }

/* ---- WeKnora 式空态 ---- */
.kb-empty {
  display: flex; flex-direction: column; align-items: center; gap: 8px;
  padding: 48px 16px;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border); border-radius: 12px;
}
.kb-empty-ic {
  width: 64px; height: 64px; border-radius: 50%;
  background: var(--zhiku-surface-2); color: var(--zhiku-ink-3);
  display: inline-flex; align-items: center; justify-content: center;
  margin-bottom: 4px;
}
.kb-empty-title { font-size: 15px; font-weight: 600; color: var(--zhiku-ink); }
.kb-empty-desc { font-size: 12.5px; color: var(--zhiku-ink-3); margin-bottom: 8px; }

/* ---- 数据带（保留） ---- */
.kb-stats {
  display: flex; align-items: center;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border); border-radius: 12px;
  padding: 16px 20px;
}
.kb-stat { flex: 1; text-align: left; }
.kb-stat-sep { width: 1px; height: 32px; background: var(--zhiku-border); margin: 0 20px; }
.kb-stat-num { font-size: 24px; font-weight: 700; color: var(--zhiku-ink); font-variant-numeric: tabular-nums; }
.kb-stat-unit { font-size: 12px; font-weight: 500; color: var(--zhiku-ink-3); margin-left: 3px; }
.kb-stat-label { font-size: 12px; color: var(--zhiku-ink-3); margin-top: 2px; }

/* ---- 使用指引（保留） ---- */
.kb-guide {
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border); border-radius: 12px;
  padding: 16px 20px;
}
.kb-section-title { margin: 0 0 10px; font-size: 14px; font-weight: 600; color: var(--zhiku-ink); }
.kb-guide-list { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 12px; }
.kb-guide-item { display: flex; gap: 10px; }
.kb-guide-ic { color: var(--zhiku-primary); flex-shrink: 0; margin-top: 2px; }
.kb-guide-title { font-size: 12.5px; font-weight: 600; color: var(--zhiku-ink); }
.kb-guide-desc { font-size: 11.5px; color: var(--zhiku-ink-3); margin-top: 2px; }
</style>
