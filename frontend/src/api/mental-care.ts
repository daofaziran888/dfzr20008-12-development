import { request } from './client'

export type FollowUpView = {
  id: number
  随访编号: string
  关联评估ID: number
  关联老人ID: number
  老人姓名: string
  跟进提示: string
  状态: string
  负责班次: string
  当前接办班次: string | null
  接手状态: string
  可见班次: string[]
  接办回执: Record<string, unknown> | null
  交接记录: Record<string, unknown> | null
  [key: string]: unknown
}

export type HandoverResult = {
  ok: boolean
  message: string
  handover?: Record<string, unknown>
  follow_up?: FollowUpView
  receipt?: Record<string, unknown>
  reviews?: Record<string, unknown>[]
  interview?: Record<string, unknown>
  review?: Record<string, unknown>
}

export type InterviewResult = {
  ok: boolean
  message: string
  interview?: Record<string, unknown>
  review?: Record<string, unknown>
  follow_up?: FollowUpView
  handover?: Record<string, unknown> | null
}

export type HealthReviewResult = {
  ok: boolean
  health_file_id: number
  随访复核: Record<string, unknown>[]
  reviews: Record<string, unknown>[]
}

function query(params: Record<string, string | number | boolean | undefined>): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== '') search.set(key, String(value))
  }
  return search.toString()
}

async function postAction(path: string, params: Record<string, string | number | boolean | undefined>) {
  const response = await request(`${path}?${query(params)}`, { method: 'POST' })
  if (!response.ok) throw new Error(`接口返回 ${response.status}，操作未生效`)
  return await response.json()
}

export async function listFollowUps(
  params: { shift?: string; status?: string; pendingOnly?: boolean } = {},
): Promise<{ items: FollowUpView[]; total: number; qualified_shifts: string[] }> {
  const response = await request(`/api/business/mental-care/follow-ups?${query({
    shift: params.shift,
    status: params.status,
    pending_only: params.pendingOnly,
  })}`)
  if (!response.ok) throw new Error('随访待办读取失败')
  return await response.json()
}

export async function createFollowUp(mentalCareId: number): Promise<HandoverResult> {
  return await postAction('/api/business/mental-care/follow-ups', { mental_care_id: mentalCareId })
}

export async function handOverFollowUp(params: {
  followUpId?: number
  mentalCareId?: number
  fromShift: string
  toShift: string
  content?: string
}): Promise<HandoverResult> {
  return await postAction('/api/business/mental-care/handovers', {
    follow_up_id: params.followUpId,
    mental_care_id: params.mentalCareId,
    from_shift: params.fromShift,
    to_shift: params.toShift,
    content: params.content,
  })
}

export async function takeOverFollowUp(params: {
  handoverId: number
  shift: string
}): Promise<HandoverResult> {
  return await postAction('/api/business/mental-care/takeovers', {
    handover_id: params.handoverId,
    shift: params.shift,
  })
}

export async function submitInterview(params: {
  followUpId: number
  shift: string
  content: string
  occurredAt?: string
  filingDelayed?: boolean
  handoverToShift?: string
  interviewId?: number
}): Promise<InterviewResult> {
  return await postAction('/api/business/mental-care/interviews', {
    follow_up_id: params.followUpId,
    shift: params.shift,
    content: params.content,
    occurred_at: params.occurredAt,
    filing_delayed: params.filingDelayed,
    handover_to_shift: params.handoverToShift,
    interview_id: params.interviewId,
  })
}

export async function completeFollowUp(followUpId: number, shift: string): Promise<HandoverResult> {
  return await postAction('/api/business/mental-care/complete', {
    follow_up_id: followUpId,
    shift,
  })
}

export async function loadHealthReviews(healthFileId: number): Promise<HealthReviewResult> {
  const response = await request(`/api/business/health-file/${healthFileId}/reviews`)
  if (!response.ok) throw new Error('健康档案复核读取失败')
  return await response.json()
}
