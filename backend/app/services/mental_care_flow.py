"""心理关怀随访交接领域服务。

把心理关怀评估里已有的「跟进提示」转成可交接的随访待办，并负责：

- 办理关怀交接（随访从「在办」变为「接班中」）
- 随访接办回执（同一老人同一次随访只能由有接办资格的一班完成）
- 访谈送档与更正（重交同一次访谈不会在健康档案重复计入）
- 健康档案复核判定（依据访谈关联的随访接办回执）

状态流转只在本服务内完成，路由层只做参数转发。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.store import store

# 随访待办状态
STATUS_IN_PROGRESS = "在办"
STATUS_TAKING_OVER = "接班中"
STATUS_TAKEN_OVER = "已接办"
STATUS_DONE = "已完成"
STATUS_PENDING_REDO = "待补做"
FOLLOW_UP_STATUSES = [
    STATUS_IN_PROGRESS,
    STATUS_TAKING_OVER,
    STATUS_TAKEN_OVER,
    STATUS_DONE,
    STATUS_PENDING_REDO,
]

# 访谈送档状态
FILING_WAITING = "待送档"
FILING_DONE = "已送档"
FILING_LATE = "送档迟到"

# 健康档案复核状态
REVIEW_PENDING = "待复核"
REVIEW_SKIPPED = "不进入复核"

# 会触发随访跟进的异常情绪
ABNORMAL_MOODS = {"焦虑", "抑郁", "孤寂"}


def _now() -> str:
    return datetime.now().replace(microsecond=0).isoformat(sep=" ")


def _next_id(module: str) -> int:
    return max((int(row.get("id", 0)) for row in store.rows(module)), default=0) + 1


def _next_code(module: str, prefix: str) -> str:
    return f"{prefix}-{_next_id(module):04d}"


def shift_record(shift: str | None) -> dict[str, Any] | None:
    """按班次名查找值班配置。"""
    if not shift:
        return None
    for row in store.rows("shift_assignment"):
        if str(row.get("班次", "")) == shift:
            return row
    return None


def shift_exists(shift: str | None) -> bool:
    return shift_record(shift) is not None


def shift_qualified(shift: str | None) -> bool:
    """班次是否具备心理关怀随访的接办资格。"""
    row = shift_record(shift)
    return bool(row and row.get("接办资格"))


def follow_up_receipt(follow_up: dict[str, Any]) -> dict[str, Any] | None:
    """取随访当前有效的接办回执。"""
    receipt_id = follow_up.get("关联接办回执ID")
    if receipt_id:
        return store.find("takeover_receipt", int(receipt_id))
    for receipt in store.rows("takeover_receipt"):
        if receipt.get("关联随访ID") == follow_up.get("id"):
            return receipt
    return None


def _active_follow_up_for_assessment(assessment_id: int) -> dict[str, Any] | None:
    for row in store.rows("follow_up"):
        if row.get("关联评估ID") == assessment_id:
            return row
    return None


def _assessment_hint(assessment: dict[str, Any]) -> str:
    hint = str(assessment.get("跟进提示") or "").strip()
    if hint:
        return hint
    mood = str(assessment.get("主要情绪") or "").strip()
    tool = str(assessment.get("评估工具") or "心理评估").strip()
    if mood in ABNORMAL_MOODS:
        return f"{tool} 评估提示：{mood}，安排随访跟进"
    return ""


def _follow_up_interviews(follow_up_id: int) -> list[dict[str, Any]]:
    return [
        row for row in store.rows("follow_up_interview")
        if row.get("关联随访ID") == follow_up_id
    ]


def _latest_interview(follow_up_id: int) -> dict[str, Any] | None:
    interviews = _follow_up_interviews(follow_up_id)
    if not interviews:
        return None
    return max(interviews, key=lambda row: (int(row.get("访谈次序", 0)), int(row.get("id", 0))))


def _follow_up_view(follow_up: dict[str, Any]) -> dict[str, Any]:
    """给列表/详情补上两班都能看到的接手状态。"""
    view = dict(follow_up)
    receipt = follow_up_receipt(follow_up)
    view["接办回执"] = dict(receipt) if receipt else None
    view["接手状态"] = (
        f"{receipt.get('接办班次', '')}已接办"
        if receipt else (
            f"{follow_up.get('当前接办班次', '')}接班中"
            if follow_up.get("状态") == STATUS_TAKING_OVER
            else "尚未交接"
        )
    )
    handover_id = follow_up.get("关联交接ID")
    handover = store.find("care_handover", int(handover_id)) if handover_id else None
    view["交接记录"] = dict(handover) if handover else None
    view["随访访谈"] = [dict(item) for item in _follow_up_interviews(int(follow_up.get("id", 0)))]
    view["可见班次"] = sorted({
        shift for shift in (
            follow_up.get("负责班次"),
            follow_up.get("当前接办班次"),
            receipt.get("接办班次") if receipt else None,
        )
        if shift
    })
    return view


def _upsert_health_review(interview: dict[str, Any]) -> dict[str, Any]:
    """按访谈登记健康档案复核，同一次访谈只保留一条（重交不重复计入）。"""
    receipt = None
    receipt_id = interview.get("关联接办回执ID")
    if receipt_id:
        receipt = store.find("takeover_receipt", int(receipt_id))
    enters_review = receipt is not None
    health_file = store.find("health_file", int(interview.get("关联健康档案ID") or 0))
    review = None
    for row in store.rows("health_review"):
        if row.get("关联访谈ID") == interview.get("id"):
            review = row
            break
    payload = {
        "关联健康档案ID": interview.get("关联健康档案ID"),
        "关联访谈ID": interview.get("id"),
        "访谈编号": interview.get("访谈编号"),
        "关联随访ID": interview.get("关联随访ID"),
        "关联接办回执ID": receipt.get("id") if receipt else None,
        "回执编号": receipt.get("回执编号") if receipt else "",
        "接办班次": receipt.get("接办班次") if receipt else "",
        "是否进入复核": enters_review,
        "复核状态": REVIEW_PENDING if enters_review else REVIEW_SKIPPED,
        "复核原因": (
            "访谈关联了随访接办回执，进入健康档案复核"
            if enters_review else "访谈尚未关联随访接办回执，不进入复核"
        ),
        "更新时间": _now(),
    }
    if review is None:
        review = {"id": _next_id("health_review"), "复核编号": _next_code("health_review", "HRVW")}
        store.rows("health_review").append(review)
    review.update(payload)
    if health_file is not None:
        entries = health_file.setdefault("随访复核", [])
        if not isinstance(entries, list):
            entries = []
            health_file["随访复核"] = entries
        entry = next(
            (item for item in entries if item.get("访谈ID") == interview.get("id")),
            None,
        )
        if entry is None:
            entry = {"访谈ID": interview.get("id")}
            entries.append(entry)
        entry.update({
            "访谈编号": interview.get("访谈编号"),
            "随访ID": interview.get("关联随访ID"),
            "是否进入复核": enters_review,
            "复核状态": payload["复核状态"],
            "关联接办回执ID": payload["关联接办回执ID"],
            "回执编号": payload["回执编号"],
        })
    return review


def _link_interviews_to_receipt(follow_up: dict[str, Any], receipt: dict[str, Any]) -> None:
    """接办回执生效后，把该随访下的访谈关联到回执并重算复核。"""
    for interview in _follow_up_interviews(int(follow_up["id"])):
        interview["关联接办回执ID"] = receipt["id"]
        if interview.get("送档状态") == FILING_WAITING:
            interview["送档状态"] = FILING_DONE
        _upsert_health_review(interview)


def ensure_follow_ups() -> list[dict[str, Any]]:
    """把已有评估里的跟进提示补成随访待办（旧评估也能直接办理第一次交接）。"""
    for assessment in store.rows("mental_care"):
        hint = _assessment_hint(assessment)
        if not hint:
            continue
        if _active_follow_up_for_assessment(int(assessment.get("id", 0))):
            continue
        create_follow_up(
            int(assessment.get("id", 0)),
            shift=assessment.get("负责班次"),
            follow_up_hint=hint,
        )
    return store.rows("follow_up")


def create_follow_up(
    mental_care_id: int,
    *,
    shift: str | None = None,
    follow_up_hint: str | None = None,
) -> dict[str, Any]:
    """由心理关怀评估生成随访待办；同一评估只保留一条。"""
    assessment = store.find("mental_care", mental_care_id)
    if assessment is None:
        return {"ok": False, "message": f"心理关怀评估 {mental_care_id} 不存在"}
    existing = _active_follow_up_for_assessment(mental_care_id)
    if existing is not None:
        return {
            "ok": True,
            "message": "该评估已有随访待办",
            "created": False,
            "follow_up": _follow_up_view(existing),
        }

    hint = (follow_up_hint or _assessment_hint(assessment)).strip()
    if not hint:
        return {"ok": False, "message": "该评估没有跟进提示，无法生成随访待办"}

    owner_shift = shift or assessment.get("负责班次") or ""
    if owner_shift and not shift_exists(owner_shift):
        # 评估上的负责人不一定是班次，落回第一个有接办资格的班次。
        owner_shift = ""
    if not owner_shift:
        qualified = [row.get("班次") for row in store.rows("shift_assignment") if row.get("接办资格")]
        owner_shift = qualified[0] if qualified else ""

    follow_up_id = _next_id("follow_up")
    follow_up = {
        "id": follow_up_id,
        "随访编号": _next_code("follow_up", "FOLW"),
        "关联评估ID": mental_care_id,
        "评估编号": assessment.get("登记编号", ""),
        "关联老人ID": assessment.get("关联老人ID"),
        "老人姓名": assessment.get("对象", ""),
        "评估工具": assessment.get("评估工具", ""),
        "主要情绪": assessment.get("主要情绪", ""),
        "跟进提示": hint,
        "状态": STATUS_IN_PROGRESS,
        "负责班次": owner_shift,
        "当前接办班次": None,
        "关联交接ID": None,
        "关联接办回执ID": None,
        "完成班次": None,
        "完成时间": None,
        "待补做": False,
        "备注说明": f"来自心理关怀评估 {assessment.get('登记编号', mental_care_id)}",
    }
    store.rows("follow_up").append(follow_up)
    return {
        "ok": True,
        "message": f"已生成随访待办 {follow_up['随访编号']}",
        "created": True,
        "follow_up": _follow_up_view(follow_up),
    }


def list_follow_ups(
    *,
    shift: str | None = None,
    status: str | None = None,
    pending_only: bool = False,
) -> dict[str, Any]:
    """列出随访待办。交接后双方班次都能看到同一条记录和接手状态。"""
    ensure_follow_ups()
    rows = list(store.rows("follow_up"))
    if shift:
        rows = [
            row for row in rows
            if shift in (row.get("负责班次"), row.get("当前接办班次"))
            or (follow_up_receipt(row) or {}).get("接办班次") == shift
            or (row.get("待补做") and shift_qualified(shift))
        ]
    if status:
        rows = [row for row in rows if row.get("状态") == status]
    if pending_only:
        rows = [
            row for row in rows
            if row.get("待补做")
            or row.get("状态") == STATUS_PENDING_REDO
            or row.get("状态") == STATUS_TAKING_OVER
        ]
    return {
        "items": [_follow_up_view(row) for row in rows],
        "total": len(rows),
        "qualified_shifts": [
            row.get("班次") for row in store.rows("shift_assignment") if row.get("接办资格")
        ],
    }


def get_follow_up(follow_up_id: int) -> dict[str, Any] | None:
    row = store.find("follow_up", follow_up_id)
    return _follow_up_view(row) if row is not None else None


def _resolve_follow_up(
    *,
    follow_up_id: int | None,
    mental_care_id: int | None,
    shift: str | None,
) -> tuple[dict[str, Any] | None, str]:
    """交接/接办时定位随访；旧评估只有跟进提示时在此补建待办。"""
    if follow_up_id:
        follow_up = store.find("follow_up", follow_up_id)
        if follow_up is None:
            return None, f"随访待办 {follow_up_id} 不存在"
        return follow_up, ""
    if mental_care_id:
        created = create_follow_up(mental_care_id, shift=shift)
        if not created["ok"]:
            return None, created["message"]
        return store.find("follow_up", int(created["follow_up"]["id"])), ""
    return None, "需提供随访ID或心理关怀评估ID"


def create_handover(
    *,
    follow_up_id: int | None = None,
    mental_care_id: int | None = None,
    from_shift: str | None = None,
    to_shift: str | None = None,
    content: str | None = None,
    interview_id: int | None = None,
    elder_id: int | None = None,
) -> dict[str, Any]:
    """办理关怀交接：随访由在办变为接班中，交班内容保留已收集的访谈。"""
    follow_up, error = _resolve_follow_up(
        follow_up_id=follow_up_id, mental_care_id=mental_care_id, shift=from_shift)
    if follow_up is None:
        return {"ok": False, "message": error}
    if follow_up.get("状态") == STATUS_DONE:
        return {"ok": False, "message": "随访已完成，不能再办理交接"}
    if follow_up.get("关联接办回执ID"):
        return {"ok": False, "message": "随访已有接办回执，不能再办理交接"}
    if follow_up.get("状态") == STATUS_TAKING_OVER:
        return {"ok": False, "message": "该随访已有待接办的交接，不能重复办理"}
    if elder_id is not None and elder_id != follow_up.get("关联老人ID"):
        return {"ok": False, "message": "老人与随访不匹配，不能合并交接"}

    if not to_shift:
        return {"ok": False, "message": "需指定接收班次"}
    if not shift_exists(to_shift):
        return {"ok": False, "message": f"班次「{to_shift}」不存在"}
    if not shift_qualified(to_shift):
        return {"ok": False, "message": f"班次「{to_shift}」没有随访接办资格"}
    source_shift = from_shift or follow_up.get("负责班次") or ""
    if source_shift and source_shift == to_shift:
        return {"ok": False, "message": "交出班次与接收班次不能相同"}

    interview = store.find("follow_up_interview", interview_id) if interview_id else None
    if interview is not None and (
        interview.get("关联随访ID") != follow_up.get("id")
        or interview.get("关联老人ID") != follow_up.get("关联老人ID")
    ):
        return {"ok": False, "message": "访谈与随访/老人不匹配，不能合并"}

    # 交班台保留交班方已经收集的访谈内容。
    if content is None:
        if interview is not None:
            content = str(interview.get("访谈内容") or "")
        else:
            latest = _latest_interview(int(follow_up["id"]))
            content = str(latest.get("访谈内容") or "") if latest else follow_up.get("跟进提示", "")
    else:
        content = str(content)

    handover_id = _next_id("care_handover")
    handover = {
        "id": handover_id,
        "交接编号": _next_code("care_handover", "HAND"),
        "关联随访ID": follow_up.get("id"),
        "随访编号": follow_up.get("随访编号"),
        "关联评估ID": follow_up.get("关联评估ID"),
        "关联老人ID": follow_up.get("关联老人ID"),
        "老人姓名": follow_up.get("老人姓名"),
        "交出班次": source_shift,
        "接收班次": to_shift,
        "交班内容": content,
        "关联访谈ID": interview.get("id") if interview else (
            (_latest_interview(int(follow_up["id"])) or {}).get("id")
        ),
        "状态": "已交接",
        "关联接办回执ID": None,
        "交接时间": _now(),
        "备注说明": "交班台保留交班方已收集的访谈内容",
    }
    store.rows("care_handover").append(handover)

    follow_up["状态"] = STATUS_TAKING_OVER
    follow_up["当前接办班次"] = to_shift
    follow_up["关联交接ID"] = handover_id
    follow_up["待补做"] = False

    return {
        "ok": True,
        "message": f"已办理关怀交接：{source_shift or '交班方'} → {to_shift}，随访进入接班中",
        "handover": dict(handover),
        "follow_up": _follow_up_view(follow_up),
    }


def takeover(
    *,
    handover_id: int | None = None,
    follow_up_id: int | None = None,
    shift: str | None = None,
    elder_id: int | None = None,
) -> dict[str, Any]:
    """办理随访接办回执；同一老人同一次随访只允许一个有资格的班次接办。"""
    if not shift:
        return {"ok": False, "message": "需指定接办班次"}
    if not shift_exists(shift):
        return {"ok": False, "message": f"班次「{shift}」不存在"}
    if not shift_qualified(shift):
        return {"ok": False, "message": f"班次「{shift}」没有随访接办资格"}

    handover = store.find("care_handover", handover_id) if handover_id else None
    if handover is None and follow_up_id:
        for row in store.rows("care_handover"):
            if row.get("关联随访ID") == follow_up_id and row.get("状态") != "已接办":
                handover = row
                break
    if handover is None:
        return {"ok": False, "message": "交接记录不存在或已接办"}
    if handover.get("状态") == "已接办" or handover.get("关联接办回执ID"):
        return {"ok": False, "message": "该交接已接办，不能重复领取"}

    follow_up = store.find("follow_up", int(handover.get("关联随访ID") or 0))
    if follow_up is None:
        return {"ok": False, "message": "交接关联的随访不存在"}
    if follow_up.get("状态") == STATUS_DONE:
        return {"ok": False, "message": "随访已完成，不能重复接办"}
    if elder_id is not None and elder_id != handover.get("关联老人ID"):
        return {"ok": False, "message": "老人与交接不匹配，不能合并其他老人的记录"}
    if follow_up_id is not None and follow_up_id != handover.get("关联随访ID"):
        return {"ok": False, "message": "随访与交接不匹配，不能合并其他随访的记录"}
    if shift != handover.get("接收班次"):
        return {
            "ok": False,
            "message": f"该交接指定由{handover.get('接收班次')}接办，{shift}不能领取",
        }
    existing = follow_up_receipt(follow_up)
    if existing is not None:
        return {
            "ok": False,
            "message": f"该随访已由{existing.get('接办班次')}接办，同一随访只能由一个班次完成",
        }

    receipt_id = _next_id("takeover_receipt")
    receipt = {
        "id": receipt_id,
        "回执编号": _next_code("takeover_receipt", "RCPT"),
        "关联交接ID": handover.get("id"),
        "交接编号": handover.get("交接编号"),
        "关联随访ID": follow_up.get("id"),
        "随访编号": follow_up.get("随访编号"),
        "关联老人ID": follow_up.get("关联老人ID"),
        "老人姓名": follow_up.get("老人姓名"),
        "接办班次": shift,
        "交出班次": handover.get("交出班次"),
        "状态": "已接办",
        "接办时间": _now(),
        "对应访谈ID": handover.get("关联访谈ID"),
        "备注说明": "随访接办回执，健康档案据此判定访谈是否进入复核",
    }
    store.rows("takeover_receipt").append(receipt)

    handover["状态"] = "已接办"
    handover["关联接办回执ID"] = receipt_id
    handover["接办时间"] = receipt["接办时间"]

    follow_up["状态"] = STATUS_TAKEN_OVER
    follow_up["当前接办班次"] = shift
    follow_up["关联接办回执ID"] = receipt_id
    follow_up["待补做"] = False

    # 交班台上已经收集的访谈随回执生效，健康档案据此进入复核。
    _link_interviews_to_receipt(follow_up, receipt)
    interviews = _follow_up_interviews(int(follow_up["id"]))
    follow_up["状态"] = STATUS_TAKEN_OVER
    # 没有随交接保留下来的访谈时，这份随访仍待接办班次补做。
    follow_up["待补做"] = not interviews

    return {
        "ok": True,
        "message": f"{shift}已接办随访 {follow_up.get('随访编号')}，回执 {receipt['回执编号']}",
        "receipt": dict(receipt),
        "handover": dict(handover),
        "follow_up": _follow_up_view(follow_up),
        "interviews": [dict(row) for row in interviews],
        "reviews": [_review_view(row) for row in store.rows("health_review")
                    if row.get("关联随访ID") == follow_up.get("id")],
    }


def complete_follow_up(*, follow_up_id: int, shift: str) -> dict[str, Any]:
    """完成随访：同一老人同一次随访只由接办回执上的班次完成。"""
    follow_up = store.find("follow_up", follow_up_id)
    if follow_up is None:
        return {"ok": False, "message": f"随访待办 {follow_up_id} 不存在"}
    if not shift_exists(shift):
        return {"ok": False, "message": f"班次「{shift}」不存在"}
    if not shift_qualified(shift):
        return {"ok": False, "message": f"班次「{shift}」没有随访接办资格"}
    if follow_up.get("状态") == STATUS_DONE:
        return {"ok": False, "message": "该随访已完成，不能重复领取"}

    receipt = follow_up_receipt(follow_up)
    if receipt is None:
        return {"ok": False, "message": "随访尚未接办，不能直接完成"}
    if shift != receipt.get("接办班次"):
        return {
            "ok": False,
            "message": f"该随访已由{receipt.get('接办班次')}接办，{shift}不能领取下一步",
        }

    follow_up["状态"] = STATUS_DONE
    follow_up["完成班次"] = shift
    follow_up["完成时间"] = _now()
    follow_up["待补做"] = False
    return {
        "ok": True,
        "message": f"{shift}已完成随访 {follow_up.get('随访编号')}",
        "follow_up": _follow_up_view(follow_up),
        "receipt": dict(receipt),
    }


def _review_view(review: dict[str, Any]) -> dict[str, Any]:
    return dict(review)


def _interview_owner(interview: dict[str, Any]) -> str:
    return str(interview.get("记录班次") or "")


def _find_interview_for_correction(
    follow_up_id: int,
    *,
    interview_id: int | None,
    sequence: int | None,
    shift: str | None,
    content: str,
    occurred_at: str | None,
) -> dict[str, Any] | None:
    if interview_id:
        row = store.find("follow_up_interview", interview_id)
        if row is not None and row.get("关联随访ID") == follow_up_id:
            return row
        return None
    interviews = _follow_up_interviews(follow_up_id)
    if sequence is not None:
        return next((row for row in interviews if int(row.get("访谈次序", 0)) == sequence), None)
    # 重交同一次访谈：同一随访、同一内容与实际发生时间，视为对已发生访谈的更正。
    return next(
        (
            row for row in interviews
            if str(row.get("访谈内容") or "") == content
            and row.get("访谈实际发生时间") == occurred_at
        ),
        None,
    )


def submit_interview(
    *,
    follow_up_id: int,
    shift: str,
    content: str,
    health_file_id: int | None = None,
    sequence: int | None = None,
    interview_id: int | None = None,
    occurred_at: str | None = None,
    filing_delayed: bool = False,
    handover_to_shift: str | None = None,
) -> dict[str, Any]:
    """访谈送档：已发生的访谈可以更正，同一次访谈只计入健康档案一次。"""
    follow_up = store.find("follow_up", follow_up_id)
    if follow_up is None:
        return {"ok": False, "message": f"随访待办 {follow_up_id} 不存在"}
    if not shift_exists(shift):
        return {"ok": False, "message": f"班次「{shift}」不存在"}
    if not str(content or "").strip():
        return {"ok": False, "message": "访谈内容不能为空"}

    receipt = follow_up_receipt(follow_up)
    allowed_shifts = {
        follow_up.get("负责班次"),
        follow_up.get("当前接办班次"),
        receipt.get("接办班次") if receipt else None,
    }
    handover_id = follow_up.get("关联交接ID")
    if handover_id:
        handover = store.find("care_handover", int(handover_id))
        if handover is not None:
            allowed_shifts.add(handover.get("交出班次"))
    allowed_shifts.discard(None)
    if shift not in allowed_shifts:
        return {
            "ok": False,
            "message": f"班次「{shift}」不是该随访的交出/接办班次，不能送档",
        }

    existing = _find_interview_for_correction(
        follow_up_id,
        interview_id=interview_id,
        sequence=sequence,
        shift=shift,
        content=content,
        occurred_at=occurred_at,
    )
    if existing is None and follow_up.get("状态") == STATUS_DONE:
        return {
            "ok": False,
            "message": "随访已完成，同一随访只能由接办班次完成，不能新增访谈",
        }
    if existing is None and receipt is not None and shift != receipt.get("接办班次"):
        return {
            "ok": False,
            "message": f"该随访已由{receipt.get('接办班次')}接办，{shift}不能新增访谈",
        }
    if existing is not None and receipt is not None and shift != receipt.get("接办班次"):
        return {
            "ok": False,
            "message": f"该随访已由{receipt.get('接办班次')}接办，{shift}不能更正访谈",
        }
    if existing is not None and receipt is None and shift != _interview_owner(existing):
        return {
            "ok": False,
            "message": f"访谈 {existing.get('访谈编号')} 由{_interview_owner(existing)}记录，{shift}不能更正",
        }

    health_file = None
    if health_file_id is not None:
        health_file = store.find("health_file", health_file_id)
        if health_file is None:
            return {"ok": False, "message": f"健康档案 {health_file_id} 不存在"}
        if health_file.get("关联老人ID") != follow_up.get("关联老人ID"):
            return {
                "ok": False,
                "message": "健康档案与随访不是同一位老人，不能把访谈合并计入",
            }
    else:
        for row in store.rows("health_file"):
            if row.get("关联老人ID") == follow_up.get("关联老人ID"):
                health_file = row
                break
    if health_file is None:
        return {"ok": False, "message": "未找到该老人的健康档案，访谈无法送档"}

    now = _now()
    if existing is None:
        sequence_value = sequence
        if sequence_value is None:
            sequence_value = max(
                (int(row.get("访谈次序", 0)) for row in _follow_up_interviews(follow_up_id)),
                default=0,
            ) + 1
        interview = {
            "id": _next_id("follow_up_interview"),
            "访谈编号": _next_code("follow_up_interview", "INVT"),
            "关联随访ID": follow_up_id,
            "随访编号": follow_up.get("随访编号"),
            "关联老人ID": follow_up.get("关联老人ID"),
            "老人姓名": follow_up.get("老人姓名"),
            "访谈次序": sequence_value,
            "访谈内容": content,
            "记录班次": shift,
            "访谈实际发生时间": occurred_at,
            "送档状态": FILING_WAITING,
            "状态": "已记录",
            "提交次数": 0,
            "关联健康档案ID": health_file.get("id"),
            "关联接办回执ID": receipt.get("id") if receipt else None,
            "首次送档时间": now,
            "最近送档时间": now,
        }
        store.rows("follow_up_interview").append(interview)
    else:
        interview = existing
        interview["访谈内容"] = content
        if occurred_at is not None:
            interview["访谈实际发生时间"] = occurred_at
        interview["记录班次"] = shift
        interview["关联健康档案ID"] = health_file.get("id")
        interview["状态"] = "已更正"
        interview["最近送档时间"] = now
    interview["提交次数"] = int(interview.get("提交次数", 0)) + 1

    if receipt is not None:
        interview["关联接办回执ID"] = receipt.get("id")
    if filing_delayed:
        interview["送档状态"] = FILING_LATE
    elif receipt is not None and shift != receipt.get("接办班次") and existing is None:
        interview["送档状态"] = FILING_LATE
    elif interview.get("送档状态") == FILING_WAITING:
        interview["送档状态"] = FILING_DONE

    review = _upsert_health_review(interview)

    handover = None
    if handover_to_shift:
        handover_result = create_handover(
            follow_up_id=follow_up_id,
            from_shift=shift,
            to_shift=handover_to_shift,
            content=content,
            interview_id=interview["id"],
        )
        if not handover_result["ok"]:
            return handover_result
        handover = handover_result["handover"]

    if handover is None:
        if receipt is None:
            # 尚未接办的随访仍留给有资格的一班，标记待补做。
            follow_up["待补做"] = True
            if follow_up.get("状态") != STATUS_TAKING_OVER:
                follow_up["状态"] = STATUS_PENDING_REDO
        else:
            follow_up["待补做"] = False
            follow_up["完成班次"] = shift
            follow_up["完成时间"] = now
            follow_up["状态"] = STATUS_DONE

    return {
        "ok": True,
        "message": (
            f"访谈 {interview['访谈编号']} 已{'更正' if existing else '记录'}并送档"
        ),
        "interview": dict(interview),
        "review": _review_view(review),
        "health_file_id": health_file.get("id"),
        "follow_up": _follow_up_view(follow_up),
        "handover": handover,
    }


def review_for_interview(interview_id: int) -> dict[str, Any]:
    """查看/重算某次访谈适用的健康档案复核。"""
    interview = store.find("follow_up_interview", interview_id)
    if interview is None:
        return {"ok": False, "message": f"访谈 {interview_id} 不存在"}
    review = _upsert_health_review(interview)
    return {"ok": True, "interview": dict(interview), "review": _review_view(review)}


def health_file_reviews(health_file_id: int) -> dict[str, Any]:
    health_file = store.find("health_file", health_file_id)
    if health_file is None:
        return {"ok": False, "message": f"健康档案 {health_file_id} 不存在"}
    reviews = [
        _review_view(row) for row in store.rows("health_review")
        if row.get("关联健康档案ID") == health_file_id
    ]
    return {
        "ok": True,
        "health_file_id": health_file_id,
        "随访复核": health_file.get("随访复核", []),
        "reviews": reviews,
    }
