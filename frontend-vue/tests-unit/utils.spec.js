import { describe, expect, it } from 'vitest'
import { formatBytes, formatDateTime, formatFileSize, formatTime } from '../src/utils/format.js'
import { emptyAnswerFor, formatAnswer, questionTypeLabel } from '../src/utils/question.js'

describe('format.js', () => {
  it('formatTime 截取到分钟，空值返回占位符', () => {
    expect(formatTime('2026-12-24 08:30:00')).toBe('2026-12-24 08:30')
    expect(formatTime('')).toBe('—')
    expect(formatTime(null)).toBe('—')
  })

  it('formatDateTime 把 SQLite 本地时间串格式化为 YYYY-MM-DD HH:mm', () => {
    expect(formatDateTime('2026-12-24 08:30:00')).toBe('2026-12-24 08:30')
    expect(formatDateTime('2026-12-24T08:30:00')).toBe('2026-12-24 08:30')
    expect(formatDateTime(null)).toBe('—')
    expect(formatDateTime('', '未知')).toBe('未知')
  })

  it('formatDateTime 无法解析时仍去掉 T 并截断', () => {
    expect(formatDateTime('not-a-date')).toBe('not-a-date')
    expect(formatDateTime('2026-12-24Tbad')).toBe('2026-12-24 bad')
  })

  it('formatFileSize 按 B/KB/MB/GB 分级', () => {
    expect(formatFileSize(0)).toBe('0 B')
    expect(formatFileSize(1536)).toBe('1.5 KB')
    expect(formatFileSize(5 * 1024 * 1024)).toBe('5.0 MB')
    expect(formatFileSize(-1)).toBe('—')
    expect(formatFileSize('abc')).toBe('—')
  })

  it('formatBytes 支持 zeroAsDash 与 null', () => {
    expect(formatBytes(0)).toBe('0 B')
    expect(formatBytes(0, { zeroAsDash: true })).toBe('—')
    expect(formatBytes(null)).toBe('—')
    expect(formatBytes(2048)).toBe('2.0 KB')
  })
})

describe('question.js', () => {
  it('题型标签未知时回退原值', () => {
    expect(questionTypeLabel('SINGLE')).toBe('单选题')
    expect(questionTypeLabel('ESSAY')).toBe('解答题')
    expect(questionTypeLabel('X')).toBe('X')
    expect(questionTypeLabel('')).toBe('')
  })

  it('formatAnswer 按题型展示答案', () => {
    expect(formatAnswer('A')).toBe('A')
    expect(formatAnswer(['A', 'C'])).toBe('A、C')
    expect(formatAnswer([])).toBe('—')
    expect(formatAnswer(true)).toBe('正确')
    expect(formatAnswer('false')).toBe('错误')
    expect(formatAnswer({ 2: '0.5', 1: '浮点数' })).toBe('第1空：浮点数；第2空：0.5')
    expect(formatAnswer(null)).toBe('—')
  })

  it('emptyAnswerFor 按题型初始化容器', () => {
    expect(emptyAnswerFor({ q_type: 'MULTI' })).toEqual([])
    expect(emptyAnswerFor({ q_type: 'FILL', options: [{ key: '1' }, { key: '2' }] }))
      .toEqual({ 1: '', 2: '' })
    expect(emptyAnswerFor({ q_type: 'SINGLE' })).toBe('')
    expect(emptyAnswerFor(null)).toBe('')
  })
})
