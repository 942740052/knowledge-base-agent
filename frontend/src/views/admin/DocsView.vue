<template>
  <!-- 文档管理 v1.7：对齐 WeKnora 知识库管理——左侧文件夹树 + 右侧文档表格
       状态徽标（doc_meta.status）/ 切片抽屉（SQLite 真身浏览编辑）/ 批量重索引 -->
  <div class="docs-page">
    <PageHeader icon="file-text" title="文档管理" sub="上传、归类、切片浏览与重新入库">
      <template #actions>
        <button type="button" class="docs-preview-btn" @click="previewOpen = true">
          <AppIcon name="search" :size="14" class="docs-upload-ic" />
          <span>预览切分</span>
        </button>
        <el-upload
          multiple
          accept=".md,.txt,.pdf,.docx"
          :auto-upload="false"
          :show-file-list="false"
          :on-change="onFiles"
        >
        <button type="button" class="docs-upload-btn">
          <AppIcon name="upload" :size="14" class="docs-upload-ic" />
          <span>上传文档</span>
        </button>
      </el-upload>
      </template>
    </PageHeader>

    <div class="docs-body">
      <!-- ===== 左侧：文件夹树 ===== -->
      <aside class="docs-side">
        <div class="ds-head">
          <span class="ds-title">目录</span>
          <div class="ds-head-btns">
            <!-- v1.48.0：分类规则管理（关键词规则 + 自动归类） -->
            <button type="button" class="ds-add" title="分类规则" @click="openRules">
              <AppIcon name="sparkles" :size="13" />
            </button>
            <button type="button" class="ds-add" title="新建根文件夹" @click="createFolder(null)">
              <AppIcon name="folder-plus" :size="13" />
            </button>
          </div>
        </div>
        <FolderTree
          v-model="folderId" :folders="folders" :total="rows.length"
          @create="createFolder" @rename="renameFolder" @remove="removeFolder"
        />
        <button
          type="button" class="ftree-unsorted"
          :class="{ 'is-active': folderId === -1 }" @click="folderId = -1"
        >
          <AppIcon name="inbox" :size="13" />
          <span>未分类</span>
          <span class="ftree-count">{{ unsortedCount }}</span>
        </button>
        <button
          v-if="unsortedCount > 0" type="button" class="ds-autoclassify"
          :disabled="classifying" @click="runAutoClassify()"
        >
          <AppIcon name="sparkles" :size="12" />
          <span>{{ classifying ? '归类中…' : `一键归类 ${unsortedCount} 篇` }}</span>
        </button>
        <div class="ds-note">删除文件夹不删除文档，文档自动归入「未分类」</div>
      </aside>

      <!-- ===== 右侧：工具行 + 表格 ===== -->
      <div class="docs-main">
        <div class="docs-toolbar">
          <div class="docs-search">
            <AppIcon name="search" :size="14" class="docs-search-ic" />
            <input v-model="search" type="text" aria-label="搜索文件名" placeholder="搜索文件名…">
          </div>
          <select v-model="uploadKbId" class="docs-kb-select" title="上传目标知识库">
            <option :value="0">上传到：默认知识库</option>
            <option v-for="kb in kbOptions" :key="kb.id" :value="kb.id">上传到：{{ kb.name }}</option>
          </select>
          <div class="docs-seg" role="group" aria-label="类型筛选">
            <button
              v-for="t in extFilters" :key="t" type="button"
              :class="['docs-seg-item', { 'is-active': extFilter === t }]"
              :aria-pressed="extFilter === t"
              @click="extFilter = t"
            >{{ t }}</button>
          </div>
        </div>

        <div class="docs-table-card">
          <div class="docs-thead">
            <div>文件名</div>
            <div>内容节</div>
            <div>切块</div>
            <div>状态</div>
            <div class="docs-col-action">操作</div>
          </div>
          <div v-for="r in filtered" :key="r.source" class="docs-row">
            <div class="docs-file" :title="r.source">
              <AppIcon name="file-text" :size="14" class="docs-file-ic" />
              <span>{{ r.name }}</span>
              <span v-if="(r.tags || []).length" class="docs-tags">
                <span v-for="t in r.tags" :key="t" class="docs-tag">{{ t }}</span>
              </span>
            </div>
            <div class="docs-cell-2"><span class="docs-mobile-label">内容节 </span>{{ r.sections }}</div>
            <div class="docs-chunks"><span class="docs-mobile-label">切块 </span>{{ r.chunks }}</div>
            <div><span class="docs-badge" :class="'is-' + r.status">{{ statusLabel(r.status) }}</span></div>
            <div class="docs-actions">
              <a href="javascript:void(0)" class="docs-act" @click="openChunks(r)">切片</a>
              <a href="javascript:void(0)" class="docs-act" @click="openMove(r)">归类</a>
              <a href="javascript:void(0)" class="docs-act" @click="reindex(r)">重新入库</a>
              <a href="javascript:void(0)" class="docs-act-del" @click="del(r)">删除</a>
            </div>
          </div>
          <div v-if="!filtered.length" class="docs-empty">该目录暂无文档</div>
        </div>

        <div class="docs-note">入库后自动切分并向量化；切片编辑将实时重嵌入并更新检索结果</div>
      </div>
    </div>

    <!-- ===== 切片抽屉（SQLite 真身浏览 + 编辑） ===== -->
    <el-drawer
      v-model="drawer" :title="drawerDoc?.name || '切片浏览'" size="min(560px, 100vw)"
      class="chunk-drawer" :append-to-body="true"
    >
      <div v-if="drawerLegacy" class="dk-legacy">
        <AppIcon name="alert-circle" :size="14" />
        该文档为旧版索引（无切片真身），点击右上角「重新入库」后即可浏览与编辑切片
      </div>
      <div v-else class="dk-list">
        <div v-for="c in chunkRows" :key="c.id" class="dk-item">
          <div class="dk-head">
            <span class="dk-no">#{{ c.chunk_index + 1 }}</span>
            <span class="dk-sec" :title="c.section">{{ c.section || '未命名节' }}</span>
            <span class="dk-time">{{ shortTime(c.updated_at) }}</span>
            <button
              v-if="editingId !== c.id" type="button" class="dk-edit"
              @click="startEdit(c)"
            >
              <AppIcon name="pencil" :size="11" /> 编辑
            </button>
          </div>
          <div v-if="editingId !== c.id" class="dk-content">{{ c.content }}</div>
          <div
            v-if="editingId !== c.id && (c.questions || []).length"
            class="dk-questions"
          >
            <span class="dk-q-label">可能的问题</span>
            <span v-for="q in c.questions" :key="q" class="dk-q">{{ q }}</span>
          </div>
          <template v-else>
            <textarea v-model="editBuf" class="dk-textarea" rows="7"></textarea>
            <div class="dk-editbar">
              <button type="button" class="dk-btn is-primary" :disabled="saving" @click="saveChunk(c)">
                <AppIcon name="save" :size="12" /> 保存并重嵌入
              </button>
              <button type="button" class="dk-btn" @click="editingId = null">取消</button>
            </div>
          </template>
        </div>
        <div v-if="!chunkRows.length" class="dk-empty">暂无切片数据</div>
      </div>
    </el-drawer>

    <!-- ===== 归类对话框 ===== -->
    <div v-if="moving" class="move-mask" @click.self="moving = null">
      <div class="move-card">
        <div class="move-title">移动「{{ moving.name }}」到…</div>
        <select v-model="moveTarget" class="move-select">
          <option :value="null">未分类</option>
          <option v-for="f in flatFolders" :key="f.id" :value="f.id">
            {{ '　'.repeat(f.depth) }}{{ f.name }}
          </option>
        </select>
        <div class="move-bar">
          <button type="button" class="dk-btn is-primary" @click="confirmMove">确定移动</button>
          <button type="button" class="dk-btn" @click="moving = null">取消</button>
        </div>
      </div>
    </div>
    <!-- ===== 分类规则管理对话框（v1.48.0：关键词规则 + 自动归类） ===== -->
    <div v-if="ruleOpen" class="move-mask" @click.self="ruleOpen = false">
      <div class="move-card rule-card">
        <div class="move-title">分类规则<span class="pv-sub">（按关键词自动归类：文件名 / 摘要 / 标签命中即落位）</span></div>
        <div class="rule-list">
          <div v-for="f in ruleDraft" :key="f.id" class="rule-row">
            <span class="rule-name" :title="f.name">{{ f.name }}</span>
            <input
              v-model.trim="f.rules" class="rule-input"
              placeholder="关键词，逗号分隔，如：制度,规范,流程（留空 = 不参与）"
            >
          </div>
          <div v-if="!ruleDraft.length" class="dk-empty">暂无文件夹——先新建文件夹再配置规则</div>
        </div>
        <div class="rule-tip">未分类文档将按「文件名 / 摘要 / 标签」包含关键词匹配，命中首个文件夹即归类</div>
        <div class="move-bar">
          <button type="button" class="dk-btn is-primary" :disabled="savingRules" @click="saveRules">
            {{ savingRules ? '保存中…' : '保存规则' }}
          </button>
          <button type="button" class="dk-btn" :disabled="classifying" @click="runAutoClassify(true)">
            {{ classifying ? '归类中…' : '一键归类' }}
          </button>
          <button type="button" class="dk-btn" @click="ruleOpen = false">关闭</button>
        </div>
      </div>
    </div>

    <!-- ===== 切分预览对话框（v1.11：上传前看切分效果，不入库） ===== -->
    <div v-if="previewOpen" class="move-mask" @click.self="previewOpen = false">
      <div class="move-card preview-card">
        <div class="move-title">切分预览<span class="pv-sub">（用当前参数实际切分，不入库）</span></div>
        <el-upload
          v-if="!previewResult"
          accept=".md,.txt,.pdf,.docx"
          :auto-upload="false"
          :show-file-list="false"
          :on-change="runPreview"
        >
          <button type="button" class="dk-btn is-primary" :disabled="previewing">
            <AppIcon name="file-text" :size="12" />
            {{ previewing ? '切分中…' : '选择文件并预览' }}
          </button>
        </el-upload>
        <template v-else>
          <div class="pv-meta">
            <span class="docs-badge is-indexed">{{ previewResult.count }} 块</span>
            <span class="pv-param">chunk_size {{ previewResult.params.chunk_size }} · overlap {{ previewResult.params.chunk_overlap }}</span>
            <span
              v-if="previewResult.params.question_enhanced"
              class="docs-badge is-indexed"
              title="入库时将为切片生成「可能的问题」并参与向量化（召回增强）"
            >问题增强</span>
            <span class="pv-name">{{ previewName }}</span>
          </div>
          <div class="pv-list">
            <div v-for="c in previewResult.chunks" :key="c.chunk_index" class="pv-item">
              <div class="dk-head">
                <span class="dk-no">#{{ c.chunk_index + 1 }}</span>
                <span class="dk-sec" :title="c.section">{{ c.section || '未命名节' }}</span>
              </div>
              <div class="pv-snippet">{{ c.preview }}</div>
            </div>
            <div v-if="previewResult.truncated" class="dk-empty">
              仅展示前 {{ previewResult.chunks.length }} 块，其余 {{ previewResult.count - previewResult.chunks.length }} 块省略
            </div>
          </div>
          <div class="move-bar">
            <button type="button" class="dk-btn" @click="previewResult = null">换个文件</button>
            <button type="button" class="dk-btn is-primary" @click="previewOpen = false">关闭</button>
          </div>
        </template>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api from '../../api/client'
import AppIcon from '../../components/AppIcon.vue'
import PageHeader from '../../components/PageHeader.vue'
import FolderTree from '../../components/FolderTree.vue'

interface DocRow {
  source: string
  name: string
  ext: string
  sections: number
  chunks: number
  status: string
  folder_id: number | null
  error?: string
  summary?: string | null
  tags?: string[]
}

interface Folder {
  id: number
  name: string
  parent_id: number | null
  doc_count: number
}

const rows = ref<DocRow[]>([])
// v1.17：上传目标知识库
const uploadKbId = ref<number>(0)
const kbOptions = ref<any[]>([])

async function loadKbOptions() {
  try {
    const { data } = await api.get('/kbs', { params: { enabled: 1 } })
    kbOptions.value = data
  } catch {
    kbOptions.value = []
  }
}
const folders = ref<Folder[]>([])
const folderId = ref<number | null>(null) // null=全部 / -1=未分类 / 文件夹 id
const search = ref('')
const extFilter = ref('全部')
const extFilters = ['全部', 'MD', 'PDF', 'DOCX', 'TXT']

const STATUS_LABELS: Record<string, string> = {
  indexed: '已就绪',
  pending: '待入库',
  indexing: '入库中',
  failed: '失败',
}
const statusLabel = (s: string) => STATUS_LABELS[s] || s

// 归类下拉：扁平化两级目录（带缩进深度）
const flatFolders = computed(() => {
  const roots = folders.value.filter((f) => f.parent_id == null)
  const out: Array<Folder & { depth: number }> = []
  for (const r of roots) {
    out.push({ ...r, depth: 0 })
    for (const c of folders.value.filter((f) => f.parent_id === r.id)) {
      out.push({ ...c, depth: 1 })
    }
  }
  return out
})

const unsortedCount = computed(() => rows.value.filter((r) => r.folder_id == null).length)

const filtered = computed(() =>
  rows.value.filter((r) => {
    if (search.value && !r.name.toLowerCase().includes(search.value.toLowerCase())) return false
    if (extFilter.value !== '全部' && r.ext !== extFilter.value) return false
    if (folderId.value === -1 && r.folder_id != null) return false
    if (folderId.value != null && folderId.value !== -1 && r.folder_id !== folderId.value) return false
    return true
  }),
)

async function load() {
  const [{ data: docs }, { data: fds }] = await Promise.all([
    api.get('/docs'),
    api.get('/docs/folders'),
  ])
  rows.value = docs.map((r: any) => ({
    ...r,
    name: r.source.split(/[\\/]/).pop(),
    ext: (r.source.split('.').pop() || '?').toUpperCase(),
    sections: (r.sections || []).length,
  }))
  folders.value = fds
}

async function onFiles(file: any) {
  const fd = new FormData()
  fd.append('file', file.raw)
  // v1.17：上传目标知识库（默认 = 默认库）
  if (uploadKbId.value) fd.append('kb_id', String(uploadKbId.value))
  try {
    const { data } = await api.post('/docs', fd, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    ElMessage.success(`入库完成：新增 ${data.added} 块`)
    load()
  } catch {
    /* 拦截器已提示 */
  }
}

// ===== 切分预览（v1.11，对齐 WeKnora chunker/preview）=====
const previewOpen = ref(false)
const previewing = ref(false)
const previewResult = ref<any | null>(null)
const previewName = ref('')

async function runPreview(file: any) {
  previewing.value = true
  previewResult.value = null
  previewName.value = file.name || ''
  try {
    const fd = new FormData()
    fd.append('file', file.raw)
    const { data } = await api.post('/docs/preview-split', fd, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    previewResult.value = data
  } catch {
    /* 拦截器已提示 */
  } finally {
    previewing.value = false
  }
}

// ===== 文件夹管理 =====
async function createFolder(parentId: number | null) {
  try {
    const { value } = await ElMessageBox.prompt('文件夹名称', '新建文件夹', {
      inputValue: '', inputPattern: /\S+/, inputErrorMessage: '名称不能为空',
    })
    await api.post('/docs/folders', { name: value.trim(), parent_id: parentId })
    load()
  } catch {
    /* 取消或校验失败 */
  }
}

async function renameFolder(f: Folder) {
  try {
    const { value } = await ElMessageBox.prompt('新的名称', '重命名文件夹', {
      inputValue: f.name, inputPattern: /\S+/, inputErrorMessage: '名称不能为空',
    })
    await api.patch(`/docs/folders/${f.id}`, { name: value.trim(), parent_id: f.parent_id })
    load()
  } catch {
    /* 取消 */
  }
}

async function removeFolder(f: Folder) {
  try {
    await ElMessageBox.confirm(
      `删除「${f.name}」？其中文档将归入「未分类」。`, '删除文件夹', { type: 'warning' },
    )
    await api.delete(`/docs/folders/${f.id}`)
    if (folderId.value === f.id) folderId.value = null
    load()
  } catch {
    /* 取消 */
  }
}

// ===== 分类规则管理（v1.48.0：关键词规则 + 一键自动归类）=====
interface RuleDraft { id: number; name: string; rules: string }
const ruleOpen = ref(false)
const ruleDraft = ref<RuleDraft[]>([])
const savingRules = ref(false)
const classifying = ref(false)

function openRules() {
  ruleDraft.value = folders.value.map((f) => ({
    id: f.id, name: f.name, rules: (f as any).rules || '',
  }))
  ruleOpen.value = true
}

async function saveRules() {
  savingRules.value = true
  try {
    await Promise.all(ruleDraft.value.map((f) =>
      api.patch(`/docs/folders/${f.id}`, {
        name: f.name,
        parent_id: folders.value.find((x) => x.id === f.id)?.parent_id ?? null,
        rules: f.rules, // 空串 = 清除规则
      }),
    ))
    ElMessage.success('分类规则已保存')
    ruleOpen.value = false
    load()
  } catch {
    /* 拦截器已提示 */
  } finally {
    savingRules.value = false
  }
}

async function runAutoClassify(fromDialog = false) {
  classifying.value = true
  try {
    const { data } = await api.post('/docs/auto-classify')
    if (data.classified > 0) {
      ElMessage.success(`已自动归类 ${data.classified} 篇${data.unsorted_after ? `，剩余 ${data.unsorted_after} 篇未命中规则` : ''}`)
    } else if (data.unsorted_before > 0) {
      ElMessage.warning('没有文档命中任何规则——可到「分类规则」里调整关键词')
    } else {
      ElMessage.success('所有文档均已归类')
    }
    if (fromDialog) ruleOpen.value = false
    load()
  } catch {
    /* 拦截器已提示 */
  } finally {
    classifying.value = false
  }
}

// ===== 文档操作 =====
async function del(row: DocRow) {
  try {
    await ElMessageBox.confirm(`确认删除「${row.source}」？`, '删除确认', { type: 'warning' })
  } catch {
    return
  }
  const { data } = await api.delete(`/docs/${encodeURIComponent(row.source)}`)
  ElMessage.success(`已删除 ${data.deleted} 块`)
  load()
}

async function reindex(row: DocRow) {
  try {
    await api.post('/docs/reindex', { sources: [row.source] })
    ElMessage.success('已加入重新入库队列，可在「任务中心」查看进度')
    load()
  } catch {
    /* 拦截器已提示 */
  }
}

// 归类
const moving = ref<DocRow | null>(null)
const moveTarget = ref<number | null>(null)

function openMove(row: DocRow) {
  moving.value = row
  moveTarget.value = row.folder_id
}

async function confirmMove() {
  if (!moving.value) return
  await api.post('/docs/move', { source: moving.value.source, folder_id: moveTarget.value })
  moving.value = null
  ElMessage.success('已归类')
  load()
}

// ===== 切片抽屉 =====
const drawer = ref(false)
const drawerDoc = ref<DocRow | null>(null)
const drawerLegacy = ref(false)
const chunkRows = ref<any[]>([])
const editingId = ref<number | null>(null)
const editBuf = ref('')
const saving = ref(false)

async function openChunks(row: DocRow) {
  drawerDoc.value = row
  drawer.value = true
  editingId.value = null
  try {
    const { data } = await api.get(`/docs/${encodeURIComponent(row.source)}/chunks`)
    drawerLegacy.value = data.origin === 'legacy'
    chunkRows.value = data.chunks || []
  } catch {
    drawerLegacy.value = true
    chunkRows.value = []
  }
}

function startEdit(c: any) {
  editingId.value = c.id
  editBuf.value = c.content
}

async function saveChunk(c: any) {
  saving.value = true
  try {
    const { data } = await api.put(`/chunks/${c.id}`, { content: editBuf.value })
    c.content = editBuf.value
    editingId.value = null
    ElMessage.success(data.changed ? '已保存并重嵌入' : '内容未变化，跳过重嵌入')
  } catch {
    /* 拦截器已提示 */
  } finally {
    saving.value = false
  }
}

const shortTime = (t: string) => (t || '').replace('T', ' ').slice(5, 16)

onMounted(async () => {
  await load()
  loadKbOptions()
})
</script>

<style scoped>
/* ---- 页面：文档管理（v1.7 双栏） ---- */
.docs-page {
  max-width: 1240px;
  margin: 0 auto;
  width: 100%;
  padding: 0 28px 28px;
}
.docs-body {
  display: grid;
  grid-template-columns: 232px minmax(0, 1fr);
  gap: 18px;
  align-items: start;
}
.docs-main { container-type: inline-size; }
@media (max-width: 960px) {
  .docs-body { grid-template-columns: minmax(0, 1fr); }
}

/* ---- 左侧文件夹面板 ---- */
.docs-side {
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  padding: 12px;
  box-shadow: var(--zhiku-shadow-1);
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.ds-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 4px 8px;
}
.ds-title {
  font-size: 11px;
  font-family: var(--zhiku-font-mono);
  color: var(--zhiku-ink-3);
  letter-spacing: .08em;
}
.ds-add {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  border: none;
  background: transparent;
  border-radius: 6px;
  color: var(--zhiku-ink-3);
  cursor: pointer;
}
.ds-add:hover { background: var(--zhiku-surface-2); color: var(--zhiku-brand-mid); }
.ds-head-btns { display: inline-flex; align-items: center; gap: 2px; }
/* v1.48.0 一键归类快捷按钮 */
.ds-autoclassify {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  width: 100%;
  margin-top: 6px;
  padding: 7px 9px;
  border: 1px dashed var(--zhiku-brand-mid);
  background: var(--zhiku-brand-wash);
  border-radius: 7px;
  font-family: inherit;
  font-size: 12px;
  font-weight: 500;
  color: var(--zhiku-brand-mid);
  cursor: pointer;
  transition: opacity .15s;
}
.ds-autoclassify:hover { opacity: .85; }
.ds-autoclassify:disabled { opacity: .55; cursor: wait; }
/* v1.48.0 分类规则对话框 */
.rule-card { width: 560px; max-width: calc(100vw - 48px); }
.rule-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-height: 320px;
  overflow-y: auto;
  margin: 12px 0 8px;
}
.rule-row {
  display: flex;
  align-items: center;
  gap: 10px;
}
.rule-name {
  flex-shrink: 0;
  width: 110px;
  font-size: 12.5px;
  font-weight: 500;
  color: var(--zhiku-ink-2);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.rule-input {
  flex: 1;
  min-width: 0;
  height: 32px;
  padding: 0 10px;
  border: 1px solid var(--zhiku-border);
  border-radius: 7px;
  background: var(--zhiku-card);
  font-family: inherit;
  font-size: 12.5px;
  color: var(--zhiku-ink);
}
.rule-input:focus { outline: none; border-color: var(--zhiku-brand-mid); }
.rule-tip {
  padding: 8px 9px;
  background: var(--zhiku-surface-2);
  border-radius: 7px;
  font-size: 10.5px;
  line-height: 1.6;
  color: var(--zhiku-ink-3);
}
.ftree-unsorted {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  height: 32px;
  padding: 0 9px;
  border: none;
  background: transparent;
  border-radius: 7px;
  font-family: inherit;
  font-size: 12.5px;
  color: var(--zhiku-ink-2);
  cursor: pointer;
}
.ftree-unsorted:hover { background: var(--zhiku-surface-2); color: var(--zhiku-ink); }
.ftree-unsorted.is-active { background: var(--zhiku-brand-wash); color: var(--zhiku-brand-mid); font-weight: 500; }
.ds-note {
  margin-top: 10px;
  padding: 8px 9px;
  background: var(--zhiku-surface-2);
  border-radius: 7px;
  font-size: 10.5px;
  line-height: 1.6;
  color: var(--zhiku-ink-3);
}

/* ---- 上传按钮 ---- */
.docs-upload-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
  background: var(--zhiku-brand-mid);
  color: var(--zhiku-primary-foreground);
  font-family: inherit;
  font-size: 13px;
  font-weight: 600;
  border: none;
  padding: 9px 18px;
  border-radius: var(--zhiku-radius-md);
  cursor: pointer;
}
.docs-upload-btn:hover { background: var(--zhiku-brand-deep); }
.docs-upload-ic { width: 14px; height: 14px; }
.docs-preview-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
  margin-right: 8px;
  background: var(--zhiku-card);
  color: var(--zhiku-ink-2);
  font-family: inherit;
  font-size: 13px;
  font-weight: 500;
  border: 1px solid var(--zhiku-border);
  padding: 8px 16px;
  border-radius: var(--zhiku-radius-md);
  cursor: pointer;
}
.docs-preview-btn:hover { border-color: var(--zhiku-brand-mid); color: var(--zhiku-brand-mid); }

/* ---- 文档标签 chips（v1.11） ---- */
.docs-tags { display: inline-flex; gap: 4px; margin-left: 8px; flex-shrink: 0; }
.docs-tag {
  font-size: 10px;
  line-height: 1;
  padding: 2px 7px;
  border-radius: 999px;
  background: var(--zhiku-brand-wash);
  color: var(--zhiku-brand-mid);
  white-space: nowrap;
}

/* ---- 工具行 ---- */
.docs-toolbar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 14px;
}
.docs-search {
  width: 240px;
  height: 36px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 12px;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-md);
}
.docs-search:focus-within { border-color: var(--zhiku-ring); }
.docs-search-ic { color: var(--zhiku-ink-3); flex-shrink: 0; }
.docs-search input {
  flex: 1;
  min-width: 0;
  border: none;
  outline: none;
  background: transparent;
  font-family: inherit;
  font-size: 13px;
  color: var(--zhiku-ink);
}
.docs-search input::placeholder { color: var(--zhiku-ink-3); }
.docs-kb-select {
  height: 36px; padding: 0 10px; border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-md); background: var(--zhiku-card);
  font-family: inherit; font-size: 12.5px; color: var(--zhiku-ink-2);
  outline: none; cursor: pointer;
}
.docs-seg {
  display: flex;
  align-items: center;
  gap: 2px;
  height: 36px;
  padding: 3px;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-md);
}
.docs-seg-item {
  height: 28px;
  padding: 0 12px;
  border: none;
  background: transparent;
  border-radius: 7px;
  font-family: inherit;
  font-size: 12.5px;
  color: var(--zhiku-ink-2);
  cursor: pointer;
}
.docs-seg-item.is-active {
  background: var(--zhiku-surface-2);
  color: var(--zhiku-ink);
  font-weight: 500;
}

/* ---- 表格卡 ---- */
.docs-table-card {
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  overflow: hidden;
  box-shadow: var(--zhiku-shadow-1);
  font-variant-numeric: tabular-nums;
}
.docs-thead {
  display: grid;
  grid-template-columns: 1fr 70px 64px 84px 190px;
  align-items: center;
  padding: 10px 16px;
  background: var(--zhiku-surface-2);
  font-size: 12px;
  color: var(--zhiku-ink-2);
}
.docs-row {
  display: grid;
  grid-template-columns: 1fr 70px 64px 84px 190px;
  align-items: center;
  height: 48px;
  padding: 0 16px;
  border-top: 1px solid var(--zhiku-border);
  font-size: 13px;
}
.docs-row:hover { background: var(--zhiku-surface-2); }
.docs-file {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  color: var(--zhiku-ink);
}
.docs-file span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.docs-file-ic { color: var(--zhiku-ink-3); flex-shrink: 0; }
.docs-cell-2 { color: var(--zhiku-ink-2); font-variant-numeric: tabular-nums; }
.docs-chunks {
  font-family: var(--zhiku-font-mono);
  font-variant-numeric: tabular-nums;
  color: var(--zhiku-ink-2);
}
.docs-badge {
  display: inline-block;
  font-family: var(--zhiku-font-mono);
  font-size: 10px;
  line-height: 1;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--zhiku-surface-2);
  color: var(--zhiku-ink-2);
}
.docs-badge.is-indexed { background: var(--zhiku-brand-wash); color: var(--zhiku-brand-mid); }
.docs-badge.is-failed { background: var(--zhiku-state-error-bg, #fdecea); color: var(--zhiku-state-error); }
.docs-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
}
.docs-col-action { text-align: right; }
.docs-actions a { font-size: 12px; text-decoration: none; }
.docs-actions a:hover { text-decoration: underline; }
.docs-mobile-label { display: none; }

@media (max-width: 700px) {
  .docs-page { padding-inline: 12px; }
}

@container (max-width: 480px) {
  .docs-search, .docs-kb-select { max-width: 100%; }
  .docs-seg { flex-wrap: wrap; height: auto; }
  .docs-thead { display: none; }
  .docs-row {
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 8px;
    height: auto;
    padding: 12px;
  }
  .docs-file, .docs-actions { grid-column: 1 / -1; }
  .docs-actions { justify-content: flex-start; flex-wrap: wrap; }
  .docs-actions a { padding-block: 5px; }
  .docs-mobile-label { display: inline; }
}
.docs-act { color: var(--zhiku-ink-2); }
.docs-act:hover { color: var(--zhiku-brand-mid); }
.docs-act-del { color: var(--zhiku-state-error); }
.docs-note {
  margin-top: 10px;
  font-family: var(--zhiku-font-mono);
  font-size: 11px;
  color: var(--zhiku-ink-3);
}
.docs-empty {
  padding: 36px 16px;
  text-align: center;
  font-size: 13px;
  color: var(--zhiku-ink-3);
  border-top: 1px solid var(--zhiku-border);
}

/* ---- 切片抽屉 ---- */
.dk-legacy {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 14px;
  background: var(--zhiku-surface-2);
  border-radius: var(--zhiku-radius-md);
  font-size: 12.5px;
  color: var(--zhiku-ink-2);
}
.dk-list { display: flex; flex-direction: column; gap: 10px; }
.dk-item {
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-md);
  overflow: hidden;
  background: var(--zhiku-card);
}
.dk-head {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 7px 11px;
  background: var(--zhiku-surface-2);
  border-bottom: 1px solid var(--zhiku-border);
}
.dk-no {
  font-family: var(--zhiku-font-mono);
  font-size: 10.5px;
  color: var(--zhiku-brand-mid);
}
.dk-sec {
  flex: 1;
  min-width: 0;
  font-size: 12px;
  color: var(--zhiku-ink);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.dk-time {
  flex-shrink: 0;
  font-family: var(--zhiku-font-mono);
  font-size: 10px;
  color: var(--zhiku-ink-3);
}
.dk-edit {
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: none;
  background: transparent;
  font-family: inherit;
  font-size: 11px;
  color: var(--zhiku-ink-3);
  cursor: pointer;
  padding: 2px 6px;
  border-radius: 5px;
}
.dk-edit:hover { color: var(--zhiku-brand-mid); background: var(--zhiku-card); }
.dk-content {
  padding: 10px 12px;
  font-size: 12.5px;
  line-height: 1.75;
  color: var(--zhiku-ink-2);
  white-space: pre-wrap;
  word-break: break-word;
  max-height: 180px;
  overflow-y: auto;
}
.dk-textarea {
  width: 100%;
  border: none;
  outline: none;
  resize: vertical;
  padding: 10px 12px;
  font-family: inherit;
  font-size: 12.5px;
  line-height: 1.7;
  color: var(--zhiku-ink);
  background: var(--zhiku-card);
}
.dk-editbar { display: flex; gap: 8px; padding: 0 12px 12px; }
.dk-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  border: 1px solid var(--zhiku-border);
  background: var(--zhiku-card);
  border-radius: 7px;
  padding: 6px 12px;
  font-family: inherit;
  font-size: 12px;
  color: var(--zhiku-ink-2);
  cursor: pointer;
}
.dk-btn:hover { border-color: var(--zhiku-brand-mid); color: var(--zhiku-brand-mid); }
.dk-btn.is-primary {
  background: var(--zhiku-brand-mid);
  border-color: var(--zhiku-brand-mid);
  color: var(--zhiku-primary-foreground);
}
.dk-btn.is-primary:hover { background: var(--zhiku-brand-deep); }
.dk-btn:disabled { opacity: .6; cursor: not-allowed; }
.dk-empty {
  padding: 32px 12px;
  text-align: center;
  font-size: 12.5px;
  color: var(--zhiku-ink-3);
}

/* ---- 切片「可能的问题」（v1.11） ---- */
.dk-questions {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 6px;
  padding: 7px 12px;
  border-top: 1px dashed var(--zhiku-border);
  background: var(--zhiku-surface-2);
}
.dk-q-label {
  flex-shrink: 0;
  font-size: 10px;
  font-family: var(--zhiku-font-mono);
  color: var(--zhiku-ink-3);
}
.dk-q {
  font-size: 11px;
  line-height: 1.5;
  color: var(--zhiku-ink-2);
}
.dk-q::before { content: '· '; color: var(--zhiku-brand-mid); }

/* ---- 切分预览对话框（v1.11） ---- */
.preview-card { width: 640px; max-height: 80vh; display: flex; flex-direction: column; }
.pv-sub { font-weight: 400; font-size: 11.5px; color: var(--zhiku-ink-3); }
.pv-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
  flex-wrap: wrap;
}
.pv-param {
  font-family: var(--zhiku-font-mono);
  font-size: 11px;
  color: var(--zhiku-ink-3);
}
.pv-name {
  margin-left: auto;
  font-size: 12px;
  color: var(--zhiku-ink-2);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 200px;
}
.pv-list {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.pv-item {
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-md);
  overflow: hidden;
}
.pv-item .dk-head { border-bottom: none; }
.pv-snippet {
  padding: 8px 12px;
  font-size: 12px;
  line-height: 1.7;
  color: var(--zhiku-ink-2);
  white-space: pre-wrap;
  word-break: break-word;
}

/* ---- 归类对话框 ---- */
.move-mask {
  position: fixed;
  inset: 0;
  z-index: 3000;
  background: rgba(20, 26, 23, .4);
  display: flex;
  align-items: center;
  justify-content: center;
}
.move-card {
  width: 340px;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  box-shadow: var(--zhiku-shadow-2);
  padding: 18px;
}
.move-title { font-size: 13.5px; font-weight: 600; color: var(--zhiku-ink); margin-bottom: 12px; }
.move-select {
  width: 100%;
  height: 36px;
  padding: 0 10px;
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-md);
  background: var(--zhiku-card);
  font-family: inherit;
  font-size: 13px;
  color: var(--zhiku-ink);
  outline: none;
}
.move-select:focus { border-color: var(--zhiku-ring); }
.move-bar { display: flex; gap: 8px; margin-top: 14px; }
</style>
