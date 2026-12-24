<template>
  <div class="admin-tenants">
    <PageHeader
      title="租户管理"
      desc="组织/学校级隔离：租户内用户与课程互相不可见；平台管理员可跨租户治理"
    >
      <template #extra>
        <el-button type="primary" @click="openCreate">新建租户</el-button>
        <el-button :loading="loading" @click="load">刷新</el-button>
      </template>
    </PageHeader>

    <el-card class="page-card" shadow="never">
      <div class="toolbar">
        <el-input
          v-model="query.keyword"
          placeholder="搜索租户编码 / 名称"
          clearable
          style="width: 280px"
          @keyup.enter="search"
          @clear="search"
        >
          <template #prefix><el-icon><Search /></el-icon></template>
        </el-input>
        <el-select v-model="query.status" placeholder="全部状态" clearable style="width: 140px" @change="search">
          <el-option label="启用" :value="1" />
          <el-option label="已停用" :value="0" />
        </el-select>
        <el-button type="primary" @click="search">查询</el-button>
        <el-button @click="reset">重置</el-button>
        <span class="stats-text" style="margin-left: auto">共 {{ total }} 个租户</span>
      </div>
    </el-card>

    <el-card class="page-card" shadow="never">
      <el-table :data="rows" v-loading="loading" stripe row-key="tenant_id">
        <el-table-column prop="tenant_id" label="ID" width="70" />
        <el-table-column label="编码" min-width="150">
          <template #default="{ row }">
            <span class="mono">{{ row.code }}</span>
            <el-tag v-if="row.is_default" size="small" type="info" effect="plain" class="ml4">
              默认租户
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="name" label="名称" min-width="170" />
        <el-table-column label="状态" width="96">
          <template #default="{ row }">
            <el-tag size="small" :type="row.status === 1 ? 'success' : 'danger'" effect="plain">
              {{ row.status === 1 ? '启用' : '已停用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="用户（启用 / 总）" width="140">
          <template #default="{ row }">
            <span>{{ row.active_user_count }} / {{ row.user_count }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="course_count" label="课程" width="90" />
        <el-table-column prop="created_at" label="创建时间" width="160">
          <template #default="{ row }"><span class="dim">{{ fmtTime(row.created_at) }}</span></template>
        </el-table-column>
        <el-table-column label="操作" width="120" fixed="right">
          <template #default="{ row }">
            <el-button
              v-if="row.status === 1"
              link
              type="warning"
              :disabled="row.is_default"
              @click="toggle(row)"
            >停用</el-button>
            <el-button v-else link type="success" @click="toggle(row)">启用</el-button>
          </template>
        </el-table-column>
        <template #empty><div class="empty-line">没有符合条件的租户</div></template>
      </el-table>

      <div class="pager">
        <el-pagination
          v-model:current-page="query.page"
          v-model:page-size="query.page_size"
          :total="total"
          :page-sizes="[10, 20, 50, 100]"
          layout="total, sizes, prev, pager, next, jumper"
          background
          @current-change="load"
          @size-change="search"
        />
      </div>
    </el-card>

    <el-dialog v-model="createVisible" title="新建租户" width="480px" align-center>
      <el-form label-width="92px">
        <el-form-item label="租户编码" required>
          <el-input v-model="createForm.code" maxlength="32"
            placeholder="如 nbdx、csu，小写字母/数字/下划线/短横线" />
        </el-form-item>
        <el-form-item label="租户名称" required>
          <el-input v-model="createForm.name" maxlength="50" placeholder="如 宁波大学" />
        </el-form-item>
      </el-form>
      <el-alert
        class="dlg-alert"
        type="info"
        :closable="false"
        show-icon
        title="编码全局唯一，创建后不建议修改。当前用户名与课程号仍是全平台唯一，跨租户不能重名。"
      />
      <template #footer>
        <el-button @click="createVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitCreate">创建</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Search } from '@element-plus/icons-vue'
import PageHeader from '../../components/PageHeader.vue'
import { api } from '../../api'
import { formatDateTime } from '../../utils/format'

const loading = ref(false)
const submitting = ref(false)
const rows = ref([])
const total = ref(0)

const query = reactive({ keyword: '', status: null, page: 1, page_size: 20 })

const createVisible = ref(false)
const createForm = reactive({ code: '', name: '' })

const fmtTime = (t) => formatDateTime(t)

async function load() {
  loading.value = true
  try {
    const params = { ...query }
    Object.keys(params).forEach((k) => {
      if (params[k] === '' || params[k] === null) delete params[k]
    })
    const data = await api.adminListTenants(params)
    rows.value = data.items || []
    total.value = data.total || 0
  } catch (e) {
    ElMessage.error(e?.message || '加载租户列表失败')
  } finally {
    loading.value = false
  }
}

function search() {
  query.page = 1
  load()
}

function reset() {
  query.keyword = ''
  query.status = null
  search()
}

function openCreate() {
  createForm.code = ''
  createForm.name = ''
  createVisible.value = true
}

async function submitCreate() {
  const code = createForm.code.trim().toLowerCase()
  const name = createForm.name.trim()
  if (!/^[a-z0-9][a-z0-9_-]{1,31}$/.test(code)) {
    ElMessage.warning('编码需为 2–32 位小写字母/数字/下划线/短横线，且以字母或数字开头')
    return
  }
  if (!name) {
    ElMessage.warning('请填写租户名称')
    return
  }
  submitting.value = true
  try {
    await api.adminCreateTenant(code, name)
    ElMessage.success('租户已创建')
    createVisible.value = false
    await load()
  } catch (e) {
    ElMessage.error(e?.message || '创建租户失败')
  } finally {
    submitting.value = false
  }
}

async function toggle(row) {
  const disable = row.status === 1
  try {
    if (disable) {
      await ElMessageBox.confirm(
        `停用「${row.name}」后，该租户下 ${row.user_count} 个用户将立即无法登录，`
        + '已登录会话在下一次请求被拒绝。确定停用？',
        '停用租户',
        { type: 'warning', confirmButtonText: '确认停用', confirmButtonClass: 'el-button--danger' },
      )
    }
    const fn = disable ? api.adminDisableTenant : api.adminEnableTenant
    await fn(row.tenant_id)
    ElMessage.success(disable ? '租户已停用' : '租户已启用')
    await load()
  } catch (e) {
    if (e !== 'cancel') ElMessage.error(e?.message || '操作失败')
  }
}

onMounted(load)
</script>

<style scoped>
.toolbar {
  display: flex;
  gap: 12px;
  align-items: center;
  flex-wrap: wrap;
}
.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 14px;
}
.stats-text { font-size: 13px; color: var(--text-secondary, #909399); }
.empty-line { padding: 24px 0; text-align: center; color: var(--text-secondary, #909399); }
.dim { color: var(--text-secondary, #909399); }
.mono { font-family: var(--font-family-number, monospace); }
.ml4 { margin-left: 4px; }
.dlg-alert { margin-top: 8px; border-radius: var(--radius-sm, 4px); }
</style>
