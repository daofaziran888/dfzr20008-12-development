"""跨模块业务接口：真实数据流、角色看板、业务规则查询。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.business import (
    agency_referral_to_care_plan,
    assign_device_to_elder,
    assign_volunteer,
    check_care_level_escalation,
    community_manager_dashboard,
    determine_care_level,
    emergency_rescue_with_notify,
    evaluate_rehab_progress,
    health_manager_dashboard,
    link_health_file_to_elder,
    nurse_dashboard,
    plan_meal_from_care,
    rate_clean_service,
    rate_meal_service,
    record_fund_with_eval,
    record_mental_care_with_health,
    return_device,
    schedule_cleaning_from_care,
    schedule_health_check_from_file,
    schedule_home_visit_from_care_plan,
    schedule_medicine_from_health,
    schedule_rehab_from_care,
    update_health_from_check,
    verify_medication_adherence,
    visit_feedback_to_health,
)
from app.services import mental_care_flow

router = APIRouter(prefix="/api/business", tags=["跨模块业务"])


# ============================================================================
# 链 1：老人档案 → 健康档案 → 照护计划
# ============================================================================

@router.post("/link-health-to-elder")
def api_link_health_to_elder(elder_id: int, health_file_id: int) -> dict[str, Any]:
    """将健康档案关联到老人并推荐照护等级。"""
    return link_health_file_to_elder(elder_id, health_file_id)


@router.post("/determine-care-level")
def api_determine_care_level(
    elder_id: int,
    health_file_id: int,
) -> dict[str, Any]:
    """自动判定照护等级。"""
    return determine_care_level(auto=True, elder_id=elder_id, health_file_id=health_file_id)


# ============================================================================
# 链 2：照护计划 → 上门探访 → 健康档案
# ============================================================================

@router.post("/schedule-home-visit")
def api_schedule_home_visit(
    care_plan_id: int,
    visit_date: str = Query(description="探访日期"),
    visitor: str = Query(description="探访人"),
) -> dict[str, Any]:
    """从照护计划生成上门探访。"""
    return schedule_home_visit_from_care_plan(care_plan_id, visit_date, visitor)


@router.post("/visit-feedback-to-health")
def api_visit_feedback(
    visit_id: int,
    health_file_id: int,
    mental_state: str = Query(description="精神状态"),
    self_care: str = Query(description="生活自理"),
    abnormal_signs: str = Query(default="", description="异常体征"),
) -> dict[str, Any]:
    """探访结果回写健康档案。"""
    return visit_feedback_to_health(visit_id, health_file_id, mental_state, self_care, abnormal_signs)


# ============================================================================
# 链 3：照护计划 → 助餐配送
# ============================================================================

@router.post("/plan-meal")
def api_plan_meal(
    care_plan_id: int,
    meal_type: str = Query(description="餐食类型"),
    delivery_addr: str = Query(description="配送地址"),
    delivery_time: str = Query(description="送达时间"),
    elder_id: int | None = Query(default=None, description="关联老人ID"),
) -> dict[str, Any]:
    """从照护计划创建助餐配送单。"""
    return plan_meal_from_care(care_plan_id, meal_type, delivery_addr, delivery_time, elder_id)


# ============================================================================
# 链 4：健康档案 → 用药提醒
# ============================================================================

@router.post("/schedule-medicine")
def api_schedule_medicine(
    health_file_id: int,
    elder_id: int = Query(description="关联老人ID"),
) -> dict[str, Any]:
    """从健康档案生成用药提醒。"""
    return schedule_medicine_from_health(health_file_id, elder_id)


@router.post("/verify-medication-adherence")
def api_verify_medication(
    visit_id: int,
    medicine_rem_ids: str = Query(description="用药提醒ID列表(逗号分隔)"),
    result: str = Query(description="核实结果"),
) -> dict[str, Any]:
    """核实用药依从性。"""
    ids = [int(x.strip()) for x in medicine_rem_ids.split(",") if x.strip()]
    return verify_medication_adherence(visit_id, ids, result)


# ============================================================================
# 链 5：照护计划 → 康复训练 → 健康检查
# ============================================================================

@router.post("/schedule-rehab")
def api_schedule_rehab(
    care_plan_id: int,
    elder_id: int,
    train_items: str = Query(description="训练项目"),
    frequency: str = Query(description="训练频次"),
) -> dict[str, Any]:
    """从照护计划生成康复训练。"""
    return schedule_rehab_from_care(care_plan_id, elder_id, train_items, frequency)


@router.post("/evaluate-rehab-progress")
def api_evaluate_rehab(rehab_id: int, progress: str = Query(description="进展评估")) -> dict[str, Any]:
    """评估康复训练进展。"""
    return evaluate_rehab_progress(rehab_id, progress)


# ============================================================================
# 链 6：健康档案 → 定期体检
# ============================================================================

@router.post("/schedule-health-check")
def api_schedule_health_check(
    health_file_id: int,
    elder_id: int,
    check_date: str = Query(description="体检日期"),
    agency: str = Query(description="体检机构"),
) -> dict[str, Any]:
    """基于健康档案安排体检。"""
    return schedule_health_check_from_file(health_file_id, elder_id, check_date, agency)


@router.post("/update-health-from-check")
def api_update_health_from_check(check_id: int) -> dict[str, Any]:
    """体检结果回写健康档案。"""
    return update_health_from_check(check_id)


# ============================================================================
# 链 7：紧急救助 → 家属通知 → 健康档案
# ============================================================================

@router.post("/emergency-rescue")
def api_emergency_rescue(
    elder_id: int,
    rescue_time: str = Query(description="求助时间"),
    rescue_method: str = Query(description="求助方式"),
    response_minutes: int = Query(description="响应时长(分钟)"),
    result: str = Query(description="处置结果"),
) -> dict[str, Any]:
    """紧急救助（含家属通知和健康档案更新）。"""
    return emergency_rescue_with_notify(elder_id, rescue_time, rescue_method, response_minutes, result)


# ============================================================================
# 链 8：照护计划 → 居家清洁 → 服务评价
# ============================================================================

@router.post("/schedule-cleaning")
def api_schedule_cleaning(
    care_plan_id: int,
    clean_items: str = Query(description="清洁项目"),
    duration: str = Query(description="服务时长"),
    supplies: str = Query(default="", description="清洁用品"),
) -> dict[str, Any]:
    """安排居家清洁。"""
    return schedule_cleaning_from_care(care_plan_id, clean_items, duration, supplies)


@router.post("/rate-meal")
def api_rate_meal(
    evaluator: str = Query(description="评价对象"),
    meal_id: int = Query(description="助餐配送ID"),
    score: int = Query(description="评分 1-5"),
    feedback: str = Query(default="", description="反馈建议"),
) -> dict[str, Any]:
    """评价助餐配送服务。"""
    return rate_meal_service(evaluator, meal_id, score, feedback)


@router.post("/rate-clean")
def api_rate_clean(
    evaluator: str = Query(description="评价对象"),
    clean_id: int = Query(description="清洁任务ID"),
    score: int = Query(description="评分 1-5"),
    feedback: str = Query(default="", description="反馈建议"),
) -> dict[str, Any]:
    """评价居家清洁服务。"""
    return rate_clean_service(evaluator, clean_id, score, feedback)


# ============================================================================
# 链 9：志愿者调配
# ============================================================================

@router.post("/assign-volunteer")
def api_assign_volunteer(
    volunteer_id: int,
    target_type: str = Query(description="目标类型: home_visit / activity_org"),
    target_id: int = Query(description="目标ID"),
    schedule: str = Query(default="2小时", description="排班时长"),
) -> dict[str, Any]:
    """分配志愿者到探访或活动。"""
    return assign_volunteer(volunteer_id, target_type, target_id, schedule)


# ============================================================================
# 链 10：辅具管理
# ============================================================================

@router.post("/assign-device")
def api_assign_device(
    device_id: int,
    elder_id: int,
    rental_days: int | None = Query(default=None, description="租借天数"),
) -> dict[str, Any]:
    """分配辅具给老人。"""
    return assign_device_to_elder(device_id, elder_id, rental_days)


@router.post("/return-device")
def api_return_device(device_id: int) -> dict[str, Any]:
    """归还辅具。"""
    return return_device(device_id)


# ============================================================================
# 链 11：心理关怀
# ============================================================================

@router.post("/record-mental-care")
def api_record_mental_care(
    elder_id: int,
    assessment_tool: str = Query(description="评估工具"),
    mood: str = Query(description="主要情绪"),
    intervention: str = Query(description="干预方式"),
) -> dict[str, Any]:
    """记录心理关怀并同步健康档案。"""
    return record_mental_care_with_health(elder_id, assessment_tool, mood, intervention)


# ============================================================================
# 链 11a：心理关怀 → 随访待办 → 关怀交接 → 接办回执 → 健康档案复核
# ============================================================================

@router.get("/mental-care/follow-ups")
def api_list_follow_ups(
    shift: str | None = Query(default=None, description="按班次取可见随访"),
    status: str | None = Query(default=None, description="随访状态"),
    pending_only: bool = Query(default=False, description="只看接班中/待补做"),
) -> dict[str, Any]:
    """随访待办列表；旧评估的跟进提示会在这里补成待办。"""
    return mental_care_flow.list_follow_ups(
        shift=shift, status=status, pending_only=pending_only)


@router.get("/mental-care/follow-ups/{follow_up_id}")
def api_get_follow_up(follow_up_id: int) -> dict[str, Any]:
    """随访详情，含两班都能看到的接手状态。"""
    follow_up = mental_care_flow.get_follow_up(follow_up_id)
    if follow_up is None:
        raise HTTPException(status_code=404, detail=f"随访待办 {follow_up_id} 不存在")
    return follow_up


@router.post("/mental-care/follow-ups")
def api_create_follow_up(
    mental_care_id: int = Query(description="心理关怀评估ID"),
    shift: str | None = Query(default=None, description="负责班次"),
    follow_up_hint: str | None = Query(default=None, description="跟进提示"),
) -> dict[str, Any]:
    """从心理关怀评估（含只有跟进提示的旧评估）生成随访待办。"""
    return mental_care_flow.create_follow_up(
        mental_care_id, shift=shift, follow_up_hint=follow_up_hint)


@router.post("/mental-care/handovers")
def api_create_handover(
    follow_up_id: int | None = Query(default=None, description="随访待办ID"),
    mental_care_id: int | None = Query(default=None, description="心理关怀评估ID"),
    from_shift: str | None = Query(default=None, description="交出班次"),
    to_shift: str = Query(description="接收班次"),
    content: str | None = Query(default=None, description="交班内容"),
    interview_id: int | None = Query(default=None, description="随交接保留的访谈ID"),
    elder_id: int | None = Query(default=None, description="老人ID（须与随访一致）"),
) -> dict[str, Any]:
    """办理关怀交接：随访由在办变为接班中。"""
    return mental_care_flow.create_handover(
        follow_up_id=follow_up_id,
        mental_care_id=mental_care_id,
        from_shift=from_shift,
        to_shift=to_shift,
        content=content,
        interview_id=interview_id,
        elder_id=elder_id,
    )


@router.post("/mental-care/takeovers")
def api_takeover(
    shift: str = Query(description="接办班次"),
    handover_id: int | None = Query(default=None, description="交接记录ID"),
    follow_up_id: int | None = Query(default=None, description="随访待办ID"),
    elder_id: int | None = Query(default=None, description="老人ID（须与随访一致）"),
) -> dict[str, Any]:
    """办理随访接办回执；同一老人同一次随访只能由一个有资格的班次接办。"""
    return mental_care_flow.takeover(
        handover_id=handover_id,
        follow_up_id=follow_up_id,
        shift=shift,
        elder_id=elder_id,
    )


@router.post("/mental-care/complete")
def api_complete_follow_up(
    follow_up_id: int = Query(description="随访待办ID"),
    shift: str = Query(description="完成班次"),
) -> dict[str, Any]:
    """完成随访；只有接办回执上的班次能领取下一步。"""
    return mental_care_flow.complete_follow_up(follow_up_id=follow_up_id, shift=shift)


@router.post("/mental-care/interviews")
def api_submit_interview(
    follow_up_id: int = Query(description="随访待办ID"),
    shift: str = Query(description="记录/送档班次"),
    content: str = Query(description="访谈内容"),
    health_file_id: int | None = Query(default=None, description="健康档案ID"),
    sequence: int | None = Query(default=None, description="访谈次序"),
    interview_id: int | None = Query(default=None, description="要更正的访谈ID"),
    occurred_at: str | None = Query(default=None, description="访谈实际发生时间"),
    filing_delayed: bool = Query(default=False, description="送档是否迟到"),
    handover_to_shift: str | None = Query(default=None, description="送档同时交接到的班次"),
) -> dict[str, Any]:
    """访谈送档/更正，并给出健康档案复核结论。"""
    return mental_care_flow.submit_interview(
        follow_up_id=follow_up_id,
        shift=shift,
        content=content,
        health_file_id=health_file_id,
        sequence=sequence,
        interview_id=interview_id,
        occurred_at=occurred_at,
        filing_delayed=filing_delayed,
        handover_to_shift=handover_to_shift,
    )


@router.get("/mental-care/interviews/{interview_id}/review")
def api_interview_review(interview_id: int) -> dict[str, Any]:
    """查看某次访谈适用的健康档案复核。"""
    return mental_care_flow.review_for_interview(interview_id)


@router.get("/health-file/{health_file_id}/reviews")
def api_health_file_reviews(health_file_id: int) -> dict[str, Any]:
    """健康档案按随访接办回执汇总的复核记录。"""
    return mental_care_flow.health_file_reviews(health_file_id)


# ============================================================================
# 链 12：机构对接 → 照护计划
# ============================================================================

@router.post("/agency-to-care-plan")
def api_agency_to_care_plan(agency_link_id: int) -> dict[str, Any]:
    """机构对接记录转为照护计划。"""
    return agency_referral_to_care_plan(agency_link_id)


# ============================================================================
# 链 13：经费使用 → 服务评价
# ============================================================================

@router.post("/record-fund")
def api_record_fund(
    project: str = Query(description="支出项目"),
    amount: float = Query(description="金额"),
    date: str = Query(description="支出日期"),
    related_service_type: str | None = Query(default=None, description="关联服务类型"),
    related_service_id: int | None = Query(default=None, description="关联服务ID"),
) -> dict[str, Any]:
    """登记支出并关联服务评价。"""
    return record_fund_with_eval(project, amount, date, related_service_type, related_service_id)


# ============================================================================
# 照护等级升级检测
# ============================================================================

@router.get("/care-level-escalation/{elder_id}")
def api_check_escalation(elder_id: int) -> dict[str, Any]:
    """综合评估是否需要升级照护等级。"""
    return check_care_level_escalation(elder_id)


# ============================================================================
# 角色看板
# ============================================================================

@router.get("/dashboard/community-manager")
def api_community_manager_dashboard() -> dict[str, Any]:
    """社区管家看板。"""
    return community_manager_dashboard()


@router.get("/dashboard/nurse")
def api_nurse_dashboard() -> dict[str, Any]:
    """护理员看板。"""
    return nurse_dashboard()


@router.get("/dashboard/health-manager")
def api_health_manager_dashboard() -> dict[str, Any]:
    """健康管理师看板。"""
    return health_manager_dashboard()