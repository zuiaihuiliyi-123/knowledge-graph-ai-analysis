<template>
  <div class="path-chain" role="list" aria-label="个人学习路径步骤">
    <template v-for="(row, i) in rows" :key="row.kp_id">
      <div
        class="chain-node"
        :class="['state-' + row.state, { 'is-next': i === 0 }]"
        role="listitem"
        :data-kp-id="row.kp_id"
      >
        <div class="chain-icon" aria-hidden="true">{{ row.meta.glyph }}</div>
        <div class="chain-content">
          <div class="chain-head">
            <span class="chain-name">{{ row.name }}</span>
            <el-tag size="small" effect="plain" type="info">
              {{ row.documentName || '课程知识点' }}
            </el-tag>
            <el-tag size="small" effect="light" :type="levelTagType(row.level)">
              {{ row.level || '未评估' }}
            </el-tag>
            <span class="state-label" :class="'state-label-' + row.state">{{ row.meta.label }}</span>
            <el-tag size="small" effect="dark" round class="step-tag">
              {{ i === 0 ? '下一步' : `第 ${i + 1} 步` }}
            </el-tag>
          </div>
          <div class="chain-reason"><b>推荐原因：</b>{{ row.reason || '按当前掌握度排序' }}</div>
          <p v-if="row.description" class="chain-desc">{{ row.description }}</p>
          <div class="chain-actions">
            <el-button
              v-if="row.question_id"
              size="small"
              :type="i === 0 ? 'primary' : 'default'"
              @click.stop="$emit('practice', row)"
            >
              开始练习
            </el-button>
            <el-button
              v-if="row.document_id"
              size="small"
              plain
              @click.stop="$emit('read', row)"
            >
              阅读讲义
            </el-button>
            <el-button size="small" text type="primary" @click.stop="$emit('prereq', row)">
              查前置知识
            </el-button>
            <span v-if="!row.question_id && !row.document_id" class="chain-empty">
              暂无关联资料或练习
            </span>
          </div>
        </div>
      </div>
      <div v-if="i < rows.length - 1" class="chain-link" aria-hidden="true">
        <el-icon><ArrowDown /></el-icon>
        <span>学习顺序</span>
      </div>
    </template>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { ArrowDown } from '@element-plus/icons-vue'

const props = defineProps({
  /** 已合并掌握度详情与路径原因的步骤（保持掌握度接口返回的顺序） */
  steps: { type: Array, default: () => [] },
})

defineEmits(['practice', 'read', 'prereq'])

const STATE_META = {
  mastered: { label: '已掌握', glyph: '✓' },
  current: { label: '当前学习', glyph: '●' },
  recommended: { label: '推荐学习', glyph: '★' },
  unlearned: { label: '待评估', glyph: '○' },
}

function stateOf(seg, index) {
  if (seg.level === '已掌握') return 'mastered'
  if (index === 0) return 'current'
  if (!seg.level || seg.level === '未评估') return 'unlearned'
  return 'recommended'
}

function levelTagType(level) {
  if (level === '已掌握') return 'success'
  if (level === '薄弱') return 'warning'
  if (level === '巩固') return 'primary'
  return 'info'
}

const rows = computed(() => (props.steps || []).map((seg, index) => {
  const state = stateOf(seg, index)
  return { ...seg, state, meta: STATE_META[state] }
}))
</script>

<style scoped>
.path-chain {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  padding: var(--space-2) 0;
}
.chain-node {
  display: flex;
  gap: var(--space-3);
  width: 100%;
  padding: var(--space-3) var(--space-4);
  background: var(--color-bg-surface);
  border: 1px solid var(--color-border);
  border-left: 4px solid var(--color-text-muted);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-card);
  transition: transform 0.15s, box-shadow 0.15s;
}
.chain-node:hover {
  transform: translateY(-1px);
  box-shadow: var(--shadow-hover);
}
.chain-node.state-mastered { border-left-color: var(--color-success); }
.chain-node.state-current {
  border-left-color: var(--color-primary);
  background: linear-gradient(120deg, rgba(91, 141, 239, .1), rgba(139, 92, 246, .06));
  border-color: var(--brand-200, #c7d2fe);
  box-shadow: 0 8px 22px -12px rgba(79, 110, 247, .45);
}
.chain-node.state-recommended { border-left-color: var(--color-warning); }
.chain-node.state-unlearned {
  border-left-color: var(--border-color, #dcdfe6);
  opacity: 0.82;
}
.chain-icon {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 16px;
  font-weight: var(--font-weight-bold);
  flex-shrink: 0;
}
.state-mastered .chain-icon {
  background: var(--el-color-success-light-9);
  color: var(--color-success);
}
.state-current .chain-icon {
  background: var(--gradient-brand, linear-gradient(135deg, #5b8def, #8b5cf6));
  color: #fff;
  box-shadow: 0 6px 14px -6px rgba(79, 110, 247, .7);
}
.state-recommended .chain-icon {
  background: var(--el-color-warning-light-9);
  color: var(--color-warning);
}
.state-unlearned .chain-icon {
  background: var(--el-fill-color-light);
  color: var(--color-text-muted);
}
.chain-content { flex: 1; min-width: 0; }
.chain-head {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  flex-wrap: wrap;
}
.chain-name {
  font-size: var(--font-size-section, 17px);
  font-weight: var(--font-weight-bold);
  color: var(--color-text-primary);
}
.state-label {
  font-size: var(--font-size-caption, 12px);
  padding: 1px 8px;
  border-radius: var(--radius-lg, 10px);
  font-weight: var(--font-weight-semibold);
}
.state-label-mastered {
  color: var(--color-success);
  background: var(--el-color-success-light-9);
}
.state-label-current {
  color: var(--color-primary);
  background: var(--color-primary-light, #eaf2ff);
}
.state-label-recommended {
  color: var(--color-warning);
  background: var(--el-color-warning-light-9);
}
.state-label-unlearned {
  color: var(--color-text-secondary);
  background: var(--el-color-info-light-9);
}
.step-tag { margin-left: auto; }
.chain-reason {
  margin-top: 8px;
  font-size: var(--font-size-label, 13px);
  color: var(--color-text-regular);
  line-height: 1.6;
}
.chain-reason b { font-weight: 600; }
.chain-desc {
  margin: 4px 0 0;
  font-size: var(--font-size-label, 13px);
  color: var(--color-text-secondary);
  line-height: 1.65;
}
.chain-actions {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  flex-wrap: wrap;
  margin-top: 10px;
}
.chain-actions .el-button { margin-left: 0; }
.chain-empty {
  font-size: var(--font-size-caption, 12px);
  color: var(--color-text-muted, #94a3b8);
}
.chain-link {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 1px;
  color: var(--brand-400, #7c95f5);
  font-size: var(--font-size-caption, 12px);
  padding: 2px 0;
}
@media (max-width: 640px) {
  .chain-node { padding: 12px; gap: 10px; }
  .step-tag { margin-left: 0; }
}
</style>
