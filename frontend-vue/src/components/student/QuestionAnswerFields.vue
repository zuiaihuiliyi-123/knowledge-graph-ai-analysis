<template>
  <!-- 单选 -->
  <el-radio-group
    v-if="question.q_type === 'SINGLE'"
    v-model="answer"
    class="practice-options"
    :disabled="disabled"
  >
    <el-radio v-for="o in question.options" :key="o.key" :value="o.key" class="practice-option">
      {{ o.key }}. {{ o.text }}
    </el-radio>
  </el-radio-group>

  <!-- 多选 -->
  <el-checkbox-group
    v-else-if="question.q_type === 'MULTI'"
    v-model="answer"
    class="practice-options"
    :disabled="disabled"
  >
    <el-checkbox v-for="o in question.options" :key="o.key" :value="o.key" class="practice-option">
      {{ o.key }}. {{ o.text }}
    </el-checkbox>
  </el-checkbox-group>

  <!-- 判断 -->
  <el-radio-group
    v-else-if="question.q_type === 'JUDGE'"
    v-model="answer"
    class="practice-options"
    :disabled="disabled"
  >
    <el-radio value="true" class="practice-option">正确</el-radio>
    <el-radio value="false" class="practice-option">错误</el-radio>
  </el-radio-group>

  <!-- 填空（多空输入；提交后进入教师批改队列，批改前不下发参考答案） -->
  <div v-else-if="question.q_type === 'FILL'" class="practice-blanks">
    <div v-for="b in question.options" :key="b.key" class="practice-blank-row">
      <span class="practice-blank-label">{{ b.label }}</span>
      <el-input
        v-model="answer[b.key]"
        class="practice-blank-input"
        :placeholder="b.hint || '填写答案'"
        :disabled="disabled"
      />
    </div>
  </div>

  <!-- 解答（教师批改后给分） -->
  <el-input
    v-else
    v-model="answer"
    type="textarea"
    :rows="5"
    maxlength="4000"
    show-word-limit
    placeholder="请写出你的解答过程（提交后由教师批改）"
    :disabled="disabled"
  />
</template>

<script setup>
defineProps({
  question: { type: Object, required: true },
  disabled: Boolean,
})
const answer = defineModel({ required: true })
</script>

<style scoped>
.practice-options {
  display: flex;
  flex-direction: column;
  gap: 8px;
  width: 100%;
}
/* 选项整行可点，长选项自动换行 */
.practice-option {
  display: flex;
  align-items: center;
  width: 100%;
  min-height: 44px;
  height: auto;
  padding: 8px 12px;
  margin-right: 0 !important;
  border: 1px solid var(--border-light, #ebeef5);
  border-radius: var(--radius-sm);
  transition: all .18s;
  cursor: pointer;
  white-space: normal;
  line-height: 1.6;
}
/* 填空题：多空输入 */
.practice-blanks {
  display: flex;
  flex-direction: column;
  gap: 10px;
  width: 100%;
}
.practice-blank-row {
  flex-wrap: wrap;
  display: flex;
  align-items: center;
  gap: 10px;
}
.practice-blank-label {
  flex: 0 0 auto;
  min-width: 56px;
  color: var(--text-secondary);
  font-size: 13px;
}
.practice-blank-input {
  flex: 1;
  min-width: 0;
  max-width: 560px;
}
.practice-option:hover { border-color: var(--brand-300); background: var(--brand-50); }
.practice-option.is-checked {
  border-color: var(--brand-500);
  background: rgba(79, 110, 247, .07);
}
.practice-option :deep(.el-radio__label),
.practice-option :deep(.el-checkbox__label) { white-space: normal; overflow-wrap: anywhere; }

@media (max-width: 767px) {
  .practice-blank-row { gap: 8px; }
  .practice-blank-input { max-width: none; }
}
</style>
