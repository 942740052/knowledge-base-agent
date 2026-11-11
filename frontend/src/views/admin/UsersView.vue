<template>
  <!-- 用户与权限 v1.5：与设计稿 page-admin-users 同源（统计行 + 表格卡 + 权限说明）
       v1.19.4：新增账号 / 角色升降 / 密码重置——管理员从「只读」升级为真管理 -->
  <div class="pg">
    <PageHeader icon="users" title="用户与权限" sub="账号管理与角色控制" />

    <!-- 统计行 + 新增入口 -->
    <div class="pg-stats">
      <span>共 {{ users.length }} 账号</span>
      <span>管理员 {{ adminCount }}</span>
      <span>员工 {{ employeeCount }}</span>
      <button type="button" class="pg-add" @click="openCreate">
        <AppIcon name="plus" :size="13" /> 新增账号
      </button>
    </div>

    <!-- 表格卡 -->
    <div class="pg-card">
      <div class="pg-tr pg-thead">
        <span>用户</span>
        <span>角色</span>
        <span>可见文档</span>
        <span>注册时间</span>
        <span>操作</span>
      </div>
      <div v-for="u in users" :key="u.id" class="pg-tr pg-row">
        <span class="pg-user">
          <AppIcon name="user-round" :size="14" class="pg-user-ic" />{{ u.username }}
          <span v-if="u.id === meId" class="pg-self">我</span>
        </span>
        <span>
          <span :class="['pg-role', u.role === 'admin' ? 'pg-role-admin' : 'pg-role-employee']">{{ u.role }}</span>
        </span>
        <span class="pg-num">{{ u.visible_docs }}</span>
        <span class="pg-num">{{ fmtDate(u.created_at) }}</span>
        <span class="pg-acts">
          <template v-if="u.id !== meId">
            <button
              type="button" class="pg-act"
              @click="toggleRole(u)"
            >{{ u.role === 'admin' ? '降为员工' : '升为管理员' }}</button>
            <button type="button" class="pg-act" @click="openReset(u)">重置密码</button>
          </template>
          <span v-else class="pg-act-none">当前账号</span>
        </span>
      </div>
      <div v-if="!users.length" class="pg-empty">暂无账号</div>
    </div>

    <!-- 权限说明卡 -->
    <div class="pg-note">admin：全部权限（文档/用户/发布区/日志）；employee：问答、会话、个人中心。员工可见文档范围由管理员在数据库中配置。角色变更即时生效（被改账号下次请求即按新角色鉴权）；系统至少保留一名管理员，且不能变更自己的角色。</div>

    <!-- 新增账号对话框 -->
    <div v-if="createOpen" class="pg-mask" @click.self="createOpen = false">
      <div class="pg-dlg">
        <div class="pg-dlg-head">
          <span>新增账号</span>
          <button type="button" class="pg-x" @click="createOpen = false">×</button>
        </div>
        <label class="pg-f">用户名 *
          <input v-model.trim="cu.username" type="text" placeholder="登录用户名">
        </label>
        <label class="pg-f">密码 *（需同时包含字母和数字）
          <input v-model="cu.password" type="password" placeholder="至少 6 位，字母 + 数字">
        </label>
        <label class="pg-f">角色
          <select v-model="cu.role">
            <option value="employee">员工</option>
            <option value="admin">管理员</option>
          </select>
        </label>
        <div class="pg-dlg-foot">
          <button type="button" class="pg-btn" @click="createOpen = false">取消</button>
          <button type="button" class="pg-btn is-primary" :disabled="saving" @click="submitCreate">创建</button>
        </div>
      </div>
    </div>

    <!-- 重置密码对话框 -->
    <div v-if="resetOpen" class="pg-mask" @click.self="resetOpen = false">
      <div class="pg-dlg">
        <div class="pg-dlg-head">
          <span>重置密码 · {{ resetTarget?.username }}</span>
          <button type="button" class="pg-x" @click="resetOpen = false">×</button>
        </div>
        <label class="pg-f">新密码 *（需同时包含字母和数字）
          <input v-model="newPwd" type="password" placeholder="至少 6 位，字母 + 数字">
        </label>
        <div class="pg-dlg-foot">
          <button type="button" class="pg-btn" @click="resetOpen = false">取消</button>
          <button type="button" class="pg-btn is-primary" :disabled="saving" @click="submitReset">重置</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api from '../../api/client'
import AppIcon from '../../components/AppIcon.vue'
import PageHeader from '../../components/PageHeader.vue'

const users = ref<any[]>([])
const meId = Number(JSON.parse(sessionStorage.getItem('zhiku_user') || '{}')?.id || 0)

const adminCount = computed(() => users.value.filter((u) => u.role === 'admin').length)
const employeeCount = computed(() => users.value.filter((u) => u.role !== 'admin').length)

const saving = ref(false)
const createOpen = ref(false)
const cu = ref({ username: '', password: '', role: 'employee' })
const resetOpen = ref(false)
const resetTarget = ref<any>(null)
const newPwd = ref('')

// 注册时间只取日期部分
function fmtDate(v?: string) {
  if (!v) return '—'
  return v.slice(0, 10)
}

async function load() {
  const { data } = await api.get('/admin/users')
  users.value = data
}

function openCreate() {
  cu.value = { username: '', password: '', role: 'employee' }
  createOpen.value = true
}

async function submitCreate() {
  if (!cu.value.username || !cu.value.password) { ElMessage.warning('用户名与密码不能为空'); return }
  saving.value = true
  try {
    await api.post('/admin/users', cu.value)
    ElMessage.success(`已创建 ${cu.value.username}（${cu.value.role}）`)
    createOpen.value = false
    await load()
  } catch { /* 拦截器已提示 */ } finally { saving.value = false }
}

async function toggleRole(u: any) {
  const role = u.role === 'admin' ? 'employee' : 'admin'
  try {
    await api.patch(`/admin/users/${u.id}`, { role })
    ElMessage.success(`${u.username} 已${role === 'admin' ? '升级为管理员' : '降为员工'}`)
    await load()
  } catch { /* 拦截器已提示 */ }
}

function openReset(u: any) {
  resetTarget.value = u
  newPwd.value = ''
  resetOpen.value = true
}

async function submitReset() {
  if (!newPwd.value) { ElMessage.warning('新密码不能为空'); return }
  saving.value = true
  try {
    await api.post(`/admin/users/${resetTarget.value.id}/reset-password`, { new_password: newPwd.value })
    ElMessage.success(`${resetTarget.value.username} 的密码已重置`)
    resetOpen.value = false
  } catch { /* 拦截器已提示 */ } finally { saving.value = false }
}

onMounted(load)
</script>

<style scoped>
/* ---- 页面：用户与权限 ---- */
.pg { max-width: 1120px; margin: 0 auto; width: 100%; padding: 0 28px 28px; }

/* 页头 */
.pg-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  margin-bottom: 16px;
}
.pg-crumb {
  font-family: var(--zhiku-font-mono);
  font-size: 11px;
  color: var(--zhiku-ink-3);
}
.pg-title {
  margin: 6px 0 4px;
  font-size: 20px;
  font-weight: 600;
  color: var(--zhiku-ink);
}
.pg-sub { font-size: 13px; color: var(--zhiku-ink-2); margin: 0; }

/* 统计行 */
.pg-stats {
  display: flex;
  align-items: center;
  gap: 24px;
  margin-bottom: 14px;
  font-family: var(--zhiku-font-mono);
  font-size: 12px;
  color: var(--zhiku-ink-3);
  font-variant-numeric: tabular-nums;
}
.pg-add {
  margin-left: auto;
  display: inline-flex; align-items: center; gap: 5px;
  border: 1px solid var(--zhiku-border); background: var(--zhiku-card);
  border-radius: 8px; padding: 6px 12px;
  font-family: inherit; font-size: 12.5px; color: var(--zhiku-ink);
  cursor: pointer; transition: border-color .15s ease, color .15s ease;
}
.pg-add:hover { border-color: var(--zhiku-brand-mid); color: var(--zhiku-brand-mid); }

/* 表格卡 */
.pg-card {
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  overflow: hidden;
  font-variant-numeric: tabular-nums;
}
.pg-tr {
  display: grid;
  grid-template-columns: 1fr 110px 120px 160px 210px;
  align-items: center;
  padding: 0 16px;
}
.pg-thead {
  background: var(--zhiku-surface-2);
  padding: 10px 16px;
  font-size: 12px;
  color: var(--zhiku-ink-2);
}
.pg-row {
  min-height: 48px;
  border-top: 1px solid var(--zhiku-border);
  font-size: 13px;
  color: var(--zhiku-ink);
}
.pg-row:hover { background: var(--zhiku-surface-2); }

.pg-user {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}
.pg-user-ic { color: var(--zhiku-ink-3); }
.pg-self {
  font-size: 10px; color: var(--zhiku-brand-mid);
  border: 1px solid color-mix(in srgb, var(--zhiku-brand-mid) 30%, transparent);
  border-radius: 999px; padding: 1px 6px;
}

.pg-role {
  display: inline-flex;
  align-items: center;
  font-family: var(--zhiku-font-mono);
  font-size: 10px;
  line-height: 1;
  padding: 3px 8px;
  border-radius: 999px;
  background: var(--zhiku-surface-2);
  border: 1px solid var(--zhiku-border);
}
.pg-role-admin { color: var(--zhiku-ink); }
.pg-role-employee { color: var(--zhiku-ink-2); }

.pg-num {
  font-family: var(--zhiku-font-mono);
  font-variant-numeric: tabular-nums;
}
.pg-acts { display: inline-flex; gap: 8px; }
.pg-act {
  border: 1px solid var(--zhiku-border); background: transparent;
  border-radius: 6px; padding: 4px 9px;
  font-family: inherit; font-size: 12px; color: var(--zhiku-ink-2);
  cursor: pointer; transition: color .15s ease, border-color .15s ease;
}
.pg-act:hover { color: var(--zhiku-brand-mid); border-color: var(--zhiku-brand-mid); }
.pg-act-none { font-size: 11px; color: var(--zhiku-ink-3); }
.pg-empty {
  padding: 36px 16px;
  text-align: center;
  font-size: 13px;
  color: var(--zhiku-ink-3);
  border-top: 1px solid var(--zhiku-border);
}

/* 权限说明卡 */
.pg-note {
  margin-top: 14px;
  background: var(--zhiku-surface-2);
  border-radius: var(--zhiku-radius-lg);
  padding: 14px 18px;
  font-size: 12px;
  color: var(--zhiku-ink-2);
}

/* 对话框 */
.pg-mask {
  position: fixed; inset: 0; z-index: 2100;
  background: rgba(15, 22, 18, .42);
  display: flex; align-items: center; justify-content: center;
}
.pg-dlg {
  width: 380px; max-width: calc(100vw - 40px);
  background: var(--zhiku-card);
  border-radius: var(--zhiku-radius-lg);
  box-shadow: var(--zhiku-shadow-2);
  padding: 16px 18px 14px;
}
.pg-dlg-head {
  display: flex; align-items: center; justify-content: space-between;
  font-size: 14.5px; font-weight: 600; color: var(--zhiku-ink);
  margin-bottom: 12px;
}
.pg-x { border: none; background: transparent; font-size: 16px; color: var(--zhiku-ink-3); cursor: pointer; }
.pg-f { display: flex; flex-direction: column; gap: 5px; font-size: 12px; color: var(--zhiku-ink-2); margin-bottom: 10px; }
.pg-f input, .pg-f select {
  border: 1px solid var(--zhiku-border); border-radius: 8px;
  padding: 8px 10px; font-family: inherit; font-size: 13px; color: var(--zhiku-ink);
  background: var(--zhiku-card); outline: none;
}
.pg-f input:focus, .pg-f select:focus { border-color: var(--zhiku-brand-mid); }
.pg-dlg-foot { display: flex; justify-content: flex-end; gap: 8px; margin-top: 4px; }
.pg-btn {
  border: 1px solid var(--zhiku-border); background: var(--zhiku-card);
  border-radius: 8px; padding: 7px 14px;
  font-family: inherit; font-size: 13px; color: var(--zhiku-ink); cursor: pointer;
}
.pg-btn.is-primary { background: var(--zhiku-primary); border-color: var(--zhiku-primary); color: var(--zhiku-primary-foreground); }
.pg-btn:disabled { opacity: .5; cursor: not-allowed; }
</style>
