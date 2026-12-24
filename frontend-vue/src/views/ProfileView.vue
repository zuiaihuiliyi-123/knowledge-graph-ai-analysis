<template>
  <div id="profile-top" class="profile-view">
    <PageHeader
      title="个人中心"
      desc="完善个人资料，资料会展示在你所加入课程的成员列表中"
    />

    <!-- 头像、昵称与账号信息合并为一条身份摘要；基本资料与账号安全并排铺满内容区 -->
    <el-card class="page-card profile-hero" shadow="never">
      <div class="hero-main">
        <button
          type="button"
          class="avatar-preview"
          aria-label="更换头像"
          title="点击更换头像"
          @click="avatarDialog = true"
        >
          <el-avatar :size="64" :src="avatarSrc">{{ initial }}</el-avatar>
          <span class="avatar-edit-badge" aria-hidden="true">
            <el-icon><Camera /></el-icon>
          </span>
        </button>
        <div class="hero-user">
          <div class="hero-name-row">
            <span class="avatar-name">{{ store.displayName || '未命名用户' }}</span>
            <el-tag size="small" :type="roleTagType" effect="dark">{{ roleText }}</el-tag>
          </div>
          <div class="avatar-sub">
            @{{ profile.username || '—' }} · 点击头像可更换（jpg / png / webp，不超过 2MB）
          </div>
        </div>
        <el-button type="primary" plain class="hero-avatar-btn" @click="avatarDialog = true">
          更换头像
        </el-button>
      </div>
      <dl class="hero-meta">
        <div class="meta-item">
          <dt>邮箱</dt>
          <dd>{{ profile.email || '—' }}</dd>
        </div>
        <div class="meta-item">
          <dt>注册时间</dt>
          <dd>{{ fmtTime(profile.created_at) }}</dd>
        </div>
      </dl>
    </el-card>

    <div class="profile-grid">
      <el-card id="profile-basic" class="page-card profile-card profile-form-card" shadow="never">
        <header class="panel-head">
          <h3 class="panel-title">基本资料</h3>
          <p class="panel-desc">补全资料后，课程成员和教师更容易认识你。</p>
        </header>

        <el-form :model="form" label-position="top" class="profile-form" @submit.prevent>
          <div class="form-grid">
            <el-form-item label="姓名">
              <el-input v-model="form.real_name" maxlength="50" placeholder="真实姓名（选填）" />
            </el-form-item>
            <el-form-item label="昵称">
              <el-input v-model="form.nickname" maxlength="50" placeholder="展示用昵称（选填）" />
            </el-form-item>
            <el-form-item label="性别">
              <el-select v-model="form.gender" placeholder="选填" clearable style="width: 100%">
                <el-option label="男" value="male" />
                <el-option label="女" value="female" />
                <el-option label="其他" value="other" />
                <el-option label="不愿透露" value="unknown" />
              </el-select>
            </el-form-item>
            <el-form-item label="学校 / 机构">
              <el-input v-model="form.school" maxlength="100" placeholder="选填" />
            </el-form-item>
          </div>

          <!-- 学生专属（管理员没有学籍，不展示这几项——后端也会静默丢弃这些字段） -->
          <template v-if="isStudent">
            <div class="form-group-title">学籍信息</div>
            <div class="form-grid">
              <el-form-item label="学号">
                <el-input v-model="form.student_no" maxlength="50" placeholder="选填" />
              </el-form-item>
              <el-form-item label="学院">
                <el-input v-model="form.college" maxlength="100" placeholder="选填" />
              </el-form-item>
              <el-form-item label="专业">
                <el-input v-model="form.major" maxlength="50" placeholder="选填" />
              </el-form-item>
              <el-form-item label="年级">
                <el-input v-model="form.grade" maxlength="20" placeholder="例如：2023 级（选填）" />
              </el-form-item>
              <el-form-item label="班级">
                <el-input v-model="form.class_name" maxlength="50" placeholder="选填" />
              </el-form-item>
            </div>
          </template>

          <!-- 教师专属（管理员不是教师，不展示工号/职称/研究方向） -->
          <template v-else-if="isTeacher">
            <div class="form-group-title">教师信息</div>
            <div class="form-grid">
              <el-form-item label="教师工号">
                <el-input v-model="form.teacher_no" maxlength="50" placeholder="选填" />
              </el-form-item>
              <el-form-item label="学院">
                <el-input v-model="form.college" maxlength="100" placeholder="选填" />
              </el-form-item>
              <el-form-item label="职称">
                <el-input v-model="form.title" maxlength="50" placeholder="例如：副教授（选填）" />
              </el-form-item>
              <el-form-item label="研究方向">
                <el-input v-model="form.research_area" maxlength="100" placeholder="选填" />
              </el-form-item>
            </div>
          </template>

          <el-form-item label="个人简介" class="bio-field">
            <el-input
              v-model="form.bio"
              type="textarea"
              :rows="3"
              maxlength="200"
              show-word-limit
              placeholder="选填，最多 200 字"
            />
          </el-form-item>

          <div class="form-actions">
            <el-button @click="load" :disabled="saving">重置</el-button>
            <el-button type="primary" :loading="saving" @click="save">保存资料</el-button>
          </div>
        </el-form>
      </el-card>

      <el-card class="page-card profile-card security-card" shadow="never">
        <header class="panel-head">
          <h3 class="panel-title">账号安全</h3>
          <p class="panel-desc">修改登录密码，或在需要时停用账号。</p>
        </header>

        <section id="profile-password" class="security-section">
          <h4 class="sub-title">修改密码</h4>
          <el-alert
            class="pwd-alert"
            type="info"
            :closable="false"
            show-icon
            title="为了账号安全，建议定期更换登录密码"
          />
          <el-form :model="pwdForm" label-position="top" class="pwd-form" @submit.prevent>
            <el-form-item label="原密码">
              <el-input
                v-model="pwdForm.old_password"
                type="password"
                show-password
                autocomplete="current-password"
                placeholder="请输入当前密码"
              />
            </el-form-item>
            <el-form-item label="新密码">
              <el-input
                v-model="pwdForm.new_password"
                type="password"
                show-password
                autocomplete="new-password"
                placeholder="至少 6 位"
              />
            </el-form-item>
            <el-form-item label="确认新密码">
              <el-input
                v-model="pwdForm.confirm_password"
                type="password"
                show-password
                autocomplete="new-password"
                placeholder="再次输入新密码"
              />
            </el-form-item>
            <div class="pwd-actions">
              <el-button type="primary" :loading="changingPwd" @click="changePassword">确认修改</el-button>
            </div>
          </el-form>
        </section>

        <section id="profile-deactivate" class="security-section">
          <h4 class="sub-title">停用账号</h4>
          <div class="danger-zone">
            <div class="danger-text">
              <div class="danger-title">停用当前账号</div>
              <div class="danger-desc">
                停用后账号将无法登录，该操作不可撤销。你的学习记录、收藏与课程数据都会保留；
                如需彻底删除账号及数据，请联系管理员处理。
              </div>
            </div>
            <el-button type="danger" plain @click="openDeactivate">停用账号</el-button>
          </div>
        </section>
      </el-card>
    </div>

    <!-- 更换头像弹窗 -->
    <el-dialog
      v-model="avatarDialog"
      title="更换头像"
      width="380px"
      align-center
      class="avatar-dialog"
    >
      <div class="av-dialog-body">
        <div class="av-dialog-preview" :class="{ 'has-image': !!avatarSrc }">
          <el-avatar :size="232" shape="square" :src="avatarSrc">{{ initial }}</el-avatar>
          <button
            v-if="avatarSrc"
            type="button"
            class="av-dialog-del"
            title="删除头像"
            @click="removeAvatar"
          >
            <el-icon><Delete /></el-icon>
          </button>
        </div>
        <div class="av-dialog-actions">
          <el-button class="av-download" :disabled="!avatarSrc" @click="downloadAvatar">下载</el-button>
          <el-upload
            class="av-upload"
            :show-file-list="false"
            :before-upload="beforeAvatarUpload"
            :http-request="doUploadAvatar"
            accept=".jpg,.jpeg,.png,.webp"
          >
            <el-button type="primary" :loading="uploading">更换</el-button>
          </el-upload>
        </div>
      </div>
    </el-dialog>

    <!-- 停用确认弹窗：密码 + 二次勾选，避免误触不可逆操作 -->
    <el-dialog
      v-model="deactivateDialog"
      title="停用账号"
      width="420px"
      align-center
      :close-on-click-modal="false"
    >
      <div class="deactivate-body">
        <el-icon class="deactivate-warn"><WarningFilled /></el-icon>
        <p class="deactivate-tip">
          停用后账号将无法登录，且该操作不可撤销。数据会保留，如需恢复请联系管理员。
        </p>
        <el-input
          v-model="deactivateForm.password"
          type="password"
          show-password
          placeholder="请输入登录密码"
        />
        <el-checkbox v-model="deactivateForm.ack" class="deactivate-ack">
          我已知晓停用后无法登录，且该操作不可撤销
        </el-checkbox>
      </div>
      <template #footer>
        <el-button :disabled="deactivating" @click="deactivateDialog = false">取消</el-button>
        <el-button
          type="danger"
          :loading="deactivating"
          :disabled="!deactivateForm.ack"
          @click="confirmDeactivate"
        >确认停用</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Camera, Delete, WarningFilled } from '@element-plus/icons-vue'
import PageHeader from '../components/PageHeader.vue'
import { api } from '../api'
import { formatDateTime } from '../utils/format'
import { useAppStore } from '../stores/app'

const store = useAppStore()
const route = useRoute()
const router = useRouter()

// 页内所有分区合并展示，不再单独设置页内导航。
// 保留 tab 查询参数，仅用于兼容旧链接与账号菜单「修改密码」的直达定位。
const SECTIONS = ['basic', 'password', 'deactivate']
const SECTION_TARGETS = {
  basic: 'profile-top',
  password: 'profile-password',
  deactivate: 'profile-deactivate',
}
const activeSection = computed(() => {
  const t = route.query.tab
  return SECTIONS.includes(t) ? t : 'basic'
})

function scrollToSection(tab) {
  nextTick(() => {
    const target = document.getElementById(SECTION_TARGETS[tab] || SECTION_TARGETS.basic)
    if (!target) return
    const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    target.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'start' })
  })
}

watch(activeSection, (tab) => scrollToSection(tab))

const isTeacher = computed(() => store.role === 'teacher')
const isStudent = computed(() => store.role === 'student')
const isAdmin = computed(() => store.role === 'admin')
const roleText = computed(() => ({ teacher: '教师', student: '学生', admin: '管理员' }[store.role] || '学生'))
const roleTagType = computed(() => ({ teacher: 'warning', student: 'success', admin: 'primary' }[store.role] || 'success'))
const profile = computed(() => store.profile || {})
const initial = computed(() => (store.displayName || '?').slice(0, 1).toUpperCase())

// 头像直链：后端对未设置头像返回 404，el-avatar 会回退到插槽里的首字母
const avatarSrc = computed(() => store.avatarUrl || undefined)

const saving = ref(false)
const uploading = ref(false)

// 头像弹窗
const avatarDialog = ref(false)

// 密码管理
const pwdForm = reactive({ old_password: '', new_password: '', confirm_password: '' })
const changingPwd = ref(false)

// 停用账号
const deactivateDialog = ref(false)
const deactivateForm = reactive({ password: '', ack: false })
const deactivating = ref(false)

const FIELDS = ['avatar_url', 'real_name', 'nickname', 'gender', 'school', 'college', 'bio',
  'student_no', 'major', 'grade', 'class_name', 'teacher_no', 'title', 'research_area']

// 各角色可提交的字段（与后端 ProfileService.editable_fields 的白名单一一对应）。
// 提交前就按角色收敛，是为了不让用户遇到「填了但保存后变空」——后端对越权字段是静默丢弃的。
const SHARED_FIELDS = ['real_name', 'nickname', 'gender', 'school', 'bio']
const STUDENT_ONLY = ['student_no', 'college', 'major', 'grade', 'class_name']
const TEACHER_ONLY = ['teacher_no', 'college', 'title', 'research_area']
const editableFields = computed(() => {
  if (isAdmin.value) return SHARED_FIELDS
  return isTeacher.value ? [...SHARED_FIELDS, ...TEACHER_ONLY] : [...SHARED_FIELDS, ...STUDENT_ONLY]
})

const form = reactive(Object.fromEntries(FIELDS.map((f) => [f, ''])))

const fmtTime = (t) => formatDateTime(t)

function fillForm(p) {
  for (const f of FIELDS) form[f] = p?.[f] ?? ''
}

async function load() {
  try {
    const data = await store.fetchProfile(true)
    fillForm(data)
  } catch (e) {
    ElMessage.error(e?.message || '加载资料失败')
  }
}

async function save() {
  saving.value = true
  try {
    // 只提交当前角色可编辑的字段；空串表示清空（后端会把空串写为 NULL）
    const payload = {}
    for (const f of editableFields.value) payload[f] = form[f] === '' ? '' : form[f]
    const data = await api.updateProfile(payload)
    store.applyProfile(data)
    fillForm(data)
    ElMessage.success('资料已保存')
  } catch (e) {
    ElMessage.error(e?.message || '保存失败')
  } finally {
    saving.value = false
  }
}

// ---- 修改密码（内联） ----
async function changePassword() {
  if (!pwdForm.old_password) { ElMessage.warning('请输入原密码'); return }
  if (!pwdForm.new_password || pwdForm.new_password.length < 6) { ElMessage.warning('新密码长度至少 6 位'); return }
  if (pwdForm.new_password !== pwdForm.confirm_password) { ElMessage.warning('两次输入的新密码不一致'); return }
  if (pwdForm.new_password === pwdForm.old_password) { ElMessage.warning('新密码不能与原密码相同'); return }
  changingPwd.value = true
  try {
    await api.changePassword({ old_password: pwdForm.old_password, new_password: pwdForm.new_password })
    ElMessage.success('密码修改成功，请使用新密码重新登录')
    pwdForm.old_password = ''
    pwdForm.new_password = ''
    pwdForm.confirm_password = ''
  } catch (err) {
    ElMessage.error(err?.message || '密码修改失败')
  } finally {
    changingPwd.value = false
  }
}

// ---- 头像 ----

/** 客户端预校验（与后端一致：类型白名单 + 2MB），避免白传一次大文件 */
function beforeAvatarUpload(file) {
  const okType = ['image/jpeg', 'image/png', 'image/webp'].includes(file.type)
  if (!okType) {
    ElMessage.error('头像格式不支持（仅 jpg / jpeg / png / webp）')
    return false
  }
  if (file.size > 2 * 1024 * 1024) {
    ElMessage.error('头像过大（最大 2MB）')
    return false
  }
  return true
}

async function doUploadAvatar(options) {
  uploading.value = true
  try {
    const fd = new FormData()
    fd.append('file', options.file)
    const data = await api.uploadAvatar(fd)
    // 立即反映到侧边栏（store.applyProfile 会同步 localStorage 里的 kg_user）
    store.applyProfile({ ...(store.profile || {}), avatar_url: data.avatar_url })
    ElMessage.success('头像已更新')
    options.onSuccess?.(data)
  } catch (e) {
    ElMessage.error(e?.message || '头像上传失败')
    options.onError?.(e)
  } finally {
    uploading.value = false
  }
}

async function removeAvatar() {
  try {
    await api.deleteAvatar()
    store.applyProfile({ ...(store.profile || {}), avatar_url: '' })
    ElMessage.success('头像已删除')
  } catch (e) {
    ElMessage.error(e?.message || '头像删除失败')
  }
}

function downloadAvatar() {
  if (!avatarSrc.value) return
  const a = document.createElement('a')
  a.href = avatarSrc.value
  a.download = `${store.displayName || 'avatar'}`
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
}

// ---- 注销账号 ----
function openDeactivate() {
  deactivateForm.password = ''
  deactivateForm.ack = false
  deactivateDialog.value = true
}

async function confirmDeactivate() {
  if (!deactivateForm.password) { ElMessage.warning('请输入登录密码'); return }
  if (!deactivateForm.ack) { ElMessage.warning('请先勾选确认项'); return }
  deactivating.value = true
  try {
    await api.deactivateAccount({ password: deactivateForm.password })
    deactivateDialog.value = false
    ElMessage.success('账号已停用')
    store.logout()
    router.push('/login')
  } catch (e) {
    ElMessage.error(e?.message || '停用失败')
  } finally {
    deactivating.value = false
  }
}

onMounted(async () => {
  await load()
  // 从旧链接或账号菜单「修改密码」进入 ?tab=password 时，加载完成后滚动到对应分区
  if (activeSection.value !== 'basic') scrollToSection(activeSection.value)
})
</script>

<style scoped>
.profile-view {
  width: 100%;
  max-width: 1440px;
  margin: 0 auto;
}

/* ===== 身份摘要：头像 + 昵称 + 角色 + 邮箱 / 注册时间 ===== */
.profile-hero { margin-bottom: 14px; }
.profile-hero :deep(.el-card__body) {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px 24px;
  padding: 12px 18px;
}
.hero-main {
  display: flex;
  flex: 1 1 300px;
  align-items: center;
  gap: 14px;
  min-width: 0;
}
.hero-user { flex: 1; min-width: 0; }
.hero-name-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.avatar-name {
  font-size: 18px;
  font-weight: 700;
  line-height: 1.3;
  color: var(--text-primary);
}
.avatar-sub {
  margin-top: 4px;
  font-size: 12.5px;
  line-height: 1.45;
  color: var(--color-text-muted);
  overflow-wrap: anywhere;
}
.hero-avatar-btn { flex-shrink: 0; }
.hero-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 26px;
  margin: 0;
  padding-left: 18px;
  border-left: 1px solid var(--border-light);
}
.meta-item { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.meta-item dt { font-size: 12px; color: var(--color-text-muted); }
.meta-item dd {
  margin: 0;
  font-size: 13px;
  font-weight: 500;
  color: var(--text-primary);
  overflow-wrap: anywhere;
}

.avatar-preview {
  position: relative;
  flex-shrink: 0;
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: transparent;
  line-height: 0;
  cursor: pointer;
}
.avatar-preview:focus-visible {
  outline: 2px solid var(--brand-400, #7c9ef9);
  outline-offset: 3px;
}
.avatar-preview :deep(.el-avatar) {
  background: var(--gradient-brand);
  font-size: 24px;
  font-weight: 700;
  box-shadow: 0 0 0 3px var(--brand-50), 0 8px 18px -8px rgba(79, 110, 247, .55);
}
.avatar-edit-badge {
  position: absolute;
  right: -2px;
  bottom: -2px;
  width: 22px;
  height: 22px;
  border-radius: 50%;
  background: var(--brand-500, #4f6ef7);
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  border: 2px solid var(--bg-card);
  box-shadow: 0 2px 6px rgba(0, 0, 0, .18);
}

/* ===== 基本资料 + 账号安全：两列铺满，窄屏自动堆叠 ===== */
.profile-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.55fr) minmax(340px, .95fr);
  gap: 16px;
  align-items: stretch;
}
.profile-card {
  height: 100%;
  margin-bottom: 0;
  scroll-margin-top: 14px;
}
.profile-card :deep(.el-card__body) { padding: 15px 20px; }

.panel-head { margin-bottom: 12px; }
.panel-title {
  margin: 0;
  font-size: 16px;
  font-weight: 700;
  line-height: 1.4;
  color: var(--text-primary);
}
.panel-desc {
  margin: 3px 0 0;
  font-size: 12.5px;
  line-height: 1.5;
  color: var(--color-text-secondary);
}

.profile-form :deep(.el-form-item) { margin-bottom: 12px; }
.profile-form :deep(.el-form-item__label),
.pwd-form :deep(.el-form-item__label) {
  height: auto;
  padding: 0 0 4px;
  line-height: 1.4;
  font-size: 12.5px;
  font-weight: 500;
  color: var(--text-secondary);
}
.form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  column-gap: 16px;
}
.form-group-title {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 6px 0 10px;
  padding-top: 12px;
  border-top: 1px dashed var(--border-light);
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary);
}
.bio-field { margin-top: var(--space-1); }
.form-actions {
  display: flex;
  justify-content: flex-end;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-2);
  margin-top: var(--space-4);
}
.form-actions :deep(.el-button) { min-width: 84px; }

/* ===== 账号安全 ===== */
.security-card { scroll-margin-top: 14px; }
.security-section { scroll-margin-top: 14px; }
.security-section + .security-section {
  margin-top: 14px;
  padding-top: 14px;
  border-top: 1px solid var(--border-light);
}
.sub-title {
  margin: 0 0 8px;
  font-size: 13.5px;
  font-weight: 600;
  line-height: 1.4;
  color: var(--text-primary);
}
.pwd-alert {
  margin-bottom: 12px;
  border-radius: var(--radius-sm);
}
.pwd-form :deep(.el-form-item) { margin-bottom: 12px; }
.pwd-actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 4px;
}
.pwd-actions :deep(.el-button) { min-width: 104px; }

.danger-zone {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 10px;
  padding: 12px 14px;
  border: 1px solid rgba(245, 108, 108, .3);
  border-radius: var(--radius-sm);
  background: rgba(245, 108, 108, .06);
}
.danger-title { font-size: 13px; font-weight: 600; color: var(--text-primary); }
.danger-desc {
  margin-top: 3px;
  font-size: 12.5px;
  line-height: 1.55;
  color: var(--color-text-muted);
}

/* ===== 更换头像弹窗 ===== */
.av-dialog-body {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: var(--space-5);
  padding: var(--space-2) 0 var(--space-3);
}
.av-dialog-preview {
  position: relative;
  line-height: 0;
  border-radius: 8px;
  overflow: hidden;
}
.av-dialog-preview :deep(.el-avatar) {
  background: var(--gradient-brand);
  font-size: 64px;
  font-weight: 700;
  border-radius: 8px;
}
.av-dialog-del {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  height: 100%;
  border: none;
  cursor: pointer;
  color: #fff;
  font-size: 26px;
  background: rgba(0, 0, 0, 0);
  opacity: 0;
  transition: opacity .18s ease, background .18s ease;
}
.av-dialog-preview.has-image:hover .av-dialog-del,
.av-dialog-preview.has-image:focus-within .av-dialog-del {
  opacity: 1;
  background: rgba(0, 0, 0, .38);
}
.av-dialog-actions {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  width: 100%;
  justify-content: center;
}
.av-dialog-actions .av-download { min-width: 120px; }
.av-dialog-actions :deep(.av-upload) { display: inline-block; }
.av-dialog-actions :deep(.av-upload .el-button) { min-width: 120px; }

/* ===== 停用确认弹窗 ===== */
.deactivate-body {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  gap: var(--space-3);
}
.deactivate-warn {
  font-size: 40px;
  color: #f56c6c;
}
.deactivate-tip {
  margin: 0 0 var(--space-2);
  font-size: 13px;
  line-height: 1.6;
  color: var(--color-text-muted);
}
.deactivate-ack {
  margin-top: var(--space-3);
  white-space: normal;
  height: auto;
  align-items: flex-start;
}

/* ===== 响应式：平板及以下单列，手机上表单再降为单列 ===== */
@media (max-width: 960px) {
  .profile-grid { grid-template-columns: minmax(0, 1fr); }
  .profile-card { height: auto; }
}
@media (max-width: 700px) {
  .profile-hero :deep(.el-card__body) { padding: 14px; gap: 12px 16px; }
  .hero-meta {
    width: 100%;
    padding-left: 0;
    border-left: none;
  }
  .profile-card :deep(.el-card__body) { padding: 14px; }
}
@media (max-width: 560px) {
  .hero-main { flex-wrap: wrap; }
  .hero-avatar-btn { width: 100%; }
  .form-grid { grid-template-columns: minmax(0, 1fr); }
  .form-actions { justify-content: stretch; }
  .form-actions :deep(.el-button) { flex: 1; }
  .pwd-actions :deep(.el-button) { width: 100%; }
}
</style>
