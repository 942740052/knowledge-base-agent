<template>
  <!-- 用户与权限 v1.5：与设计稿 page-admin-users 同源（统计行 + 表格卡 + 权限说明） -->
  <div class="pg">
    <div class="pg-head">
      <div class="pg-head-left">
        <div class="pg-crumb">管理区 / 用户</div>
        <h1 class="pg-title">用户与权限</h1>
        <p class="pg-sub">账号管理与角色控制</p>
      </div>
    </div>

    <!-- 统计行 -->
    <div class="pg-stats">
      <span>共 {{ users.length }} 账号</span>
      <span>管理员 {{ adminCount }}</span>
      <span>员工 {{ employeeCount }}</span>
    </div>

    <!-- 表格卡 -->
    <div class="pg-card">
      <div class="pg-tr pg-thead">
        <span>用户</span>
        <span>角色</span>
        <span>可见文档</span>
        <span>注册时间</span>
      </div>
      <div v-for="u in users" :key="u.id" class="pg-tr pg-row">
        <span class="pg-user">
          <AppIcon name="user-round" :size="14" class="pg-user-ic" />{{ u.username }}
        </span>
        <span>
          <span :class="['pg-role', u.role === 'admin' ? 'pg-role-admin' : 'pg-role-employee']">{{ u.role }}</span>
        </span>
        <span class="pg-num">{{ u.visible_docs }}</span>
        <span class="pg-num">{{ fmtDate(u.created_at) }}</span>
      </div>
      <div v-if="!users.length" class="pg-empty">暂无账号</div>
    </div>

    <!-- 权限说明卡 -->
    <div class="pg-note">admin：全部权限（文档/用户/空间/日志）；employee：问答、会话、个人中心。员工可见文档范围由管理员在数据库中配置。</div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import api from '../../api/client'
import AppIcon from '../../components/AppIcon.vue'

const users = ref<any[]>([])

const adminCount = computed(() => users.value.filter((u) => u.role === 'admin').length)
const employeeCount = computed(() => users.value.filter((u) => u.role !== 'admin').length)

// 注册时间只取日期部分
function fmtDate(v?: string) {
  if (!v) return '—'
  return v.slice(0, 10)
}

onMounted(async () => {
  const { data } = await api.get('/admin/users')
  users.value = data
})
</script>

<style scoped>
/* ---- 页面：用户与权限 ---- */
.pg { max-width: 1120px; margin: 0 auto; }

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
  gap: 24px;
  margin-bottom: 14px;
  font-family: var(--zhiku-font-mono);
  font-size: 12px;
  color: var(--zhiku-ink-3);
  font-variant-numeric: tabular-nums;
}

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
  grid-template-columns: 1fr 110px 120px 160px;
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
  height: 48px;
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
</style>
