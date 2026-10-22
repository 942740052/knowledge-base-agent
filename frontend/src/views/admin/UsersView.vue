<template>
  <div class="page" style="max-width: var(--content-w); margin: 0 auto">
    <div class="page-title">用户与权限</div>
    <el-table :data="users" size="default" stripe>
      <el-table-column prop="username" label="用户" min-width="160" />
      <el-table-column label="角色" width="120">
        <template #default="{ row }">
          <el-tag size="small" :type="row.role === 'admin' ? 'success' : 'info'" effect="plain">
            {{ row.role }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="visible_docs" label="可见文档" width="120" align="center" />
      <el-table-column prop="created_at" label="注册时间" min-width="160" />
    </el-table>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import api from '../../api/client'

const users = ref<any[]>([])
onMounted(async () => {
  const { data } = await api.get('/admin/users')
  users.value = data
})
</script>

<style scoped>
.page-title { font-size: 16px; font-weight: 600; margin-bottom: 16px; }
</style>
