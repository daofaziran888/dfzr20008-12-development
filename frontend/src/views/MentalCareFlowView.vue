<template>
  <section class="page" data-module="mental_care_follow_up">
    <header class="page-head">
      <div>
        <h2>随访交班台</h2>
        <p class="page-desc">
          心理关怀评估的跟进提示在这里转成可交接的随访待办；交接后甲、乙两班都能看到接手状态。
        </p>
      </div>
      <div class="page-actions">
        <label class="shift-picker">
          <span>当前班次</span>
          <select v-model="currentShift" data-testid="current-shift">
            <option v-for="shift in shifts" :key="shift" :value="shift">{{ shift }}</option>
          </select>
        </label>
        <button class="btn" data-testid="refresh" type="button" @click="reload">刷新</button>
      </div>
    </header>

    <div class="stat-row">
      <article class="stat-card">
        <span class="stat-label">随访待办</span>
        <strong class="stat-value" data-testid="stat-total">{{ followUps.length }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">接班中</span>
        <strong class="stat-value" data-testid="stat-taking-over">{{ takingOverCount }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">已接办</span>
        <strong class="stat-value" data-testid="stat-taken-over">{{ takenOverCount }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">待补做</span>
        <strong class="stat-value" data-testid="stat-pending-redo">{{ pendingRedoCount }}</strong>
      </article>
    </div>

    <p v-if="message" class="notice-text" data-testid="message">{{ message }}</p>
    <p v-if="errorMessage" class="error-text" data-testid="error">{{ errorMessage }}</p>

    <div class="handover-grid">
      <article class="handover-panel">
        <h3>第一次交接</h3>
        <p class="panel-desc">旧评估只有跟进提示也能从这里生成随访并办理交接。</p>
        <form class="stack-form" @submit.prevent="startFromAssessment">
          <label>
            <span>心理关怀评估</span>
            <select v-model.number="assessmentId" data-testid="assessment-select" required>
              <option v-for="item in assessments" :key="item.id" :value="item.id">
                {{ item.登记编号 }} · {{ item.对象 }} · {{ item.跟进提示 }}
              </option>
            </select>
          </label>
          <div class="form-row">
            <label>
              <span>交出班次</span>
              <select v-model="handoverFrom" data-testid="handover-from">
                <option v-for="shift in shifts" :key="shift" :value="shift">{{ shift }}</option>
              </select>
            </label>
            <label>
              <span>接收班次</span>
              <select v-model="handoverTo" data-testid="handover-to">
                <option v-for="shift in shifts" :key="shift" :value="shift">{{ shift }}</option>
              </select>
            </label>
          </div>
          <button class="btn primary" data-testid="start-handover" type="submit" :disabled="busy">
            生成随访并交接
          </button>
        </form>
      </article>

      <article class="handover-panel">
        <h3>访谈送档</h3>
        <p class="panel-desc">
          送档时同时办理交接，交班台会保留已经收集的访谈内容；重交同一次访谈只做更正。
        </p>
        <form class="stack-form" @submit.prevent="sendInterview">
          <label>
            <span>随访待办</span>
            <select v-model.number="interviewFollowUpId" data-testid="interview-follow-up" required>
              <option v-for="item in followUps" :key="item.id" :value="item.id">
                {{ item.随访编号 }} · {{ item.老人姓名 }} · {{ item.状态 }}
              </option>
            </select>
          </label>
          <label>
            <span>访谈内容</span>
            <textarea v-model="interviewContent" rows="3" data-testid="interview-content" required />
          </label>
          <div class="form-row">
            <label>
              <span>访谈实际发生时间</span>
              <input v-model="interviewOccurredAt" data-testid="interview-occurred-at" placeholder="2025-11-25 09:00" />
            </label>
            <label>
              <span>送档同时交接给</span>
              <select v-model="interviewHandoverTo" data-testid="interview-handover-to">
                <option value="">不交接</option>
                <option v-for="shift in shifts" :key="shift" :value="shift">{{ shift }}</option>
              </select>
            </label>
          </div>
          <label class="inline-check">
            <input v-model="interviewDelayed" type="checkbox" data-testid="interview-delayed" />
            <span>送档迟到</span>
          </label>
          <label>
            <span>更正已有访谈</span>
            <select v-model.number="interviewId" data-testid="interview-id">
              <option :value="0">这是新的一次访谈</option>
              <option v-for="item in interviews" :key="item.id" :value="item.id">
                {{ item.访谈编号 }} · 次序 {{ item.访谈次序 }} · {{ item.送档状态 }}
              </option>
            </select>
          </label>
          <button class="btn primary" data-testid="submit-interview" type="submit" :disabled="busy">
            送档访谈
          </button>
        </form>
      </article>
    </div>

    <table class="data-table">
      <thead>
        <tr>
          <th>随访编号</th>
          <th>老人</th>
          <th>跟进提示</th>
          <th>当前状态</th>
          <th>接手状态</th>
          <th>可见班次</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="item in followUps" :key="item.id" :data-testid="`follow-up-${item.id}`" :data-status="item.状态">
          <td>{{ item.随访编号 }}</td>
          <td>{{ item.老人姓名 }}</td>
          <td>{{ item.跟进提示 }}</td>
          <td>{{ item.状态 }}</td>
          <td data-testid="takeover-state">{{ item.接手状态 }}</td>
          <td>{{ item.可见班次.join('、') }}</td>
          <td class="row-actions">
            <button
              v-if="pendingHandover(item)"
              class="link"
              type="button"
              :data-testid="`takeover-${item.id}`"
              @click="takeOver(item)"
            >
              接办回执
            </button>
            <button
              class="link"
              type="button"
              :data-testid="`complete-${item.id}`"
              @click="complete(item)"
            >
              完成随访
            </button>
          </td>
        </tr>
        <tr v-if="!followUps.length">
          <td colspan="7" class="empty-state">当前班次没有可见的随访待办</td>
        </tr>
      </tbody>
    </table>

    <section class="review-panel">
      <h3>健康档案复核</h3>
      <p class="panel-desc">健康档案根据关联的随访接办回执决定访谈是否进入复核。</p>
      <div class="form-row">
        <label>
          <span>健康档案</span>
          <input v-model.number="healthFileId" data-testid="health-file-id" type="number" min="1" />
        </label>
        <button class="btn" data-testid="load-reviews" type="button" @click="loadReviews">查询复核</button>
      </div>
      <table v-if="reviews.length" class="data-table">
        <thead>
          <tr>
            <th>访谈编号</th>
            <th>复核状态</th>
            <th>回执编号</th>
            <th>接办班次</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in reviews" :key="String(row.关联访谈ID)" :data-testid="`review-${row.关联访谈ID}`">
            <td>{{ row.访谈编号 }}</td>
            <td>{{ row.复核状态 }}</td>
            <td>{{ row.回执编号 || '—' }}</td>
            <td>{{ row.接办班次 || '—' }}</td>
          </tr>
        </tbody>
      </table>
    </section>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'

import {
  completeFollowUp,
  createFollowUp,
  handOverFollowUp,
  listFollowUps,
  loadHealthReviews,
  submitInterview,
  takeOverFollowUp,
  type FollowUpView,
} from '@/api/mental-care'
import { listEntries } from '@/api/backend-service'
import type { EntryRow } from '@/data/types'

type Assessment = EntryRow & { 跟进提示?: string }
type InterviewRow = Record<string, unknown> & { id: number; 访谈编号?: string; 访谈次序?: number; 送档状态?: string }

const shifts = ['甲班', '乙班', '丙班']
const qualifiedShifts = new Set(['甲班', '乙班'])
const currentShift = ref('甲班')
const followUps = ref<FollowUpView[]>([])
const interviews = ref<InterviewRow[]>([])
const assessments = ref<Assessment[]>([])
const busy = ref(false)
const message = ref('')
const errorMessage = ref('')

const assessmentId = ref(0)
const handoverFrom = ref('甲班')
const handoverTo = ref('乙班')

const interviewFollowUpId = ref(0)
const interviewContent = ref('')
const interviewOccurredAt = ref('')
const interviewHandoverTo = ref('')
const interviewDelayed = ref(false)
const interviewId = ref(0)

const healthFileId = ref(8)
const reviews = ref<Record<string, unknown>[]>([])

const takingOverCount = computed(() => followUps.value.filter((item) => item.状态 === '接班中').length)
const takenOverCount = computed(() => followUps.value.filter((item) => item.状态 === '已接办' || item.状态 === '已完成').length)
const pendingRedoCount = computed(() =>
  followUps.value.filter((item) => item.状态 === '待补做' || item.待补做).length)

function pendingHandover(item: FollowUpView): boolean {
  const handover = item.交接记录 as Record<string, unknown> | null
  return item.状态 === '接班中' && !!handover && handover.状态 !== '已接办'
}

function flash(text: string) {
  message.value = text
  errorMessage.value = ''
}

function fail(error: unknown) {
  errorMessage.value = error instanceof Error ? error.message : '操作失败'
  message.value = ''
}

async function reload() {
  try {
    const payload = await listFollowUps()
    followUps.value = payload.items
    if (!interviewFollowUpId.value && payload.items.length) {
      interviewFollowUpId.value = payload.items[0].id
    }
    interviews.value = await loadAllInterviews()
  } catch (error) {
    fail(error)
  }
}

async function loadAllInterviews(): Promise<InterviewRow[]> {
  const rows: InterviewRow[] = []
  for (const item of followUps.value) {
    const list = (item as Record<string, unknown>).随访访谈
    if (Array.isArray(list)) {
      for (const row of list) {
        if (row && typeof row === 'object' && 'id' in row) {
          rows.push(row as InterviewRow)
        }
      }
    }
  }
  return rows
}

async function loadAssessments() {
  try {
    const payload = await listEntries('mental_care', { size: '200' })
    assessments.value = payload.items.filter((row) => String(row.跟进提示 ?? '').trim() !== '')
    if (!assessmentId.value && assessments.value.length) assessmentId.value = assessments.value[0].id
  } catch (error) {
    fail(error)
  }
}

async function startFromAssessment() {
  if (!assessmentId.value) {
    fail(new Error('请选择心理关怀评估'))
    return
  }
  if (handoverFrom.value === handoverTo.value) {
    fail(new Error('交出班次与接收班次不能相同'))
    return
  }
  if (!qualifiedShifts.has(handoverTo.value)) {
    fail(new Error(`班次「${handoverTo.value}」没有随访接办资格`))
    return
  }
  busy.value = true
  try {
    const created = await createFollowUp(assessmentId.value)
    if (!created.ok || !created.follow_up) throw new Error(created.message)
    const result = await handOverFollowUp({
      followUpId: created.follow_up.id,
      fromShift: handoverFrom.value,
      toShift: handoverTo.value,
    })
    if (!result.ok) throw new Error(result.message)
    flash(result.message)
    await reload()
  } catch (error) {
    fail(error)
  } finally {
    busy.value = false
  }
}

async function sendInterview() {
  if (!interviewFollowUpId.value) {
    fail(new Error('请选择随访待办'))
    return
  }
  busy.value = true
  try {
    const result = await submitInterview({
      followUpId: interviewFollowUpId.value,
      shift: currentShift.value,
      content: interviewContent.value,
      occurredAt: interviewOccurredAt.value || undefined,
      filingDelayed: interviewDelayed.value,
      handoverToShift: interviewHandoverTo.value || undefined,
      interviewId: interviewId.value || undefined,
    })
    if (!result.ok) throw new Error(result.message)
    flash(result.message)
    interviewContent.value = ''
    interviewId.value = 0
    await reload()
  } catch (error) {
    fail(error)
  } finally {
    busy.value = false
  }
}

async function takeOver(item: FollowUpView) {
  const handover = item.交接记录 as Record<string, unknown> | null
  if (!handover) {
    fail(new Error('该随访还没有交接记录'))
    return
  }
  try {
    const result = await takeOverFollowUp({
      handoverId: Number(handover.id),
      shift: currentShift.value,
    })
    if (!result.ok) throw new Error(result.message)
    flash(result.message)
    await reload()
  } catch (error) {
    fail(error)
  }
}

async function complete(item: FollowUpView) {
  try {
    const result = await completeFollowUp(item.id, currentShift.value)
    if (!result.ok) throw new Error(result.message)
    flash(result.message)
    await reload()
  } catch (error) {
    fail(error)
  }
}

async function loadReviews() {
  try {
    const payload = await loadHealthReviews(healthFileId.value)
    reviews.value = payload.reviews ?? []
    flash(`健康档案 ${healthFileId.value} 共 ${reviews.value.length} 条随访复核`)
  } catch (error) {
    fail(error)
  }
}

watch(currentShift, reload)
onMounted(async () => {
  await loadAssessments()
  await reload()
})
</script>
