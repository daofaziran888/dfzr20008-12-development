"""心理关怀随访交接 / 接办回执 / 健康档案复核的业务规则测试。"""
from __future__ import annotations


def _follow_up_id(client, mental_care_id: int) -> int:
    resp = client.post("/api/business/mental-care/follow-ups", params={
        "mental_care_id": mental_care_id})
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    return int(data["follow_up"]["id"])


class TestFollowUpHandover:
    """随访待办与关怀交接。"""

    def test_old_assessment_hint_can_start_first_handover(self, client, seed_store):
        """旧评估只有跟进提示时，仍能从原评估办理第一次交接。"""
        resp = client.get("/api/business/mental-care/follow-ups")
        assert resp.status_code == 200
        assert resp.json()["total"] == 3

        resp = client.post("/api/business/mental-care/handovers", params={
            "mental_care_id": 1, "from_shift": "甲班", "to_shift": "乙班"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is True
        assert data["handover"]["关联评估ID"] == 1
        assert data["follow_up"]["状态"] == "接班中"
        assert data["follow_up"]["接手状态"] == "乙班接班中"

    def test_handover_is_visible_to_both_shifts(self, client, seed_store):
        follow_up_id = _follow_up_id(client, 3)
        client.post("/api/business/mental-care/handovers", params={
            "follow_up_id": follow_up_id, "from_shift": "甲班", "to_shift": "乙班"})

        for shift in ("甲班", "乙班"):
            resp = client.get("/api/business/mental-care/follow-ups",
                              params={"shift": shift, "pending_only": True})
            data = resp.json()
            assert data["total"] == 1
            item = data["items"][0]
            assert item["id"] == follow_up_id
            assert item["状态"] == "接班中"
            assert item["接手状态"] == "乙班接班中"
            assert "甲班" in item["可见班次"] and "乙班" in item["可见班次"]

    def test_handover_rejects_shift_without_qualification(self, client, seed_store):
        follow_up_id = _follow_up_id(client, 1)
        resp = client.post("/api/business/mental-care/handovers", params={
            "follow_up_id": follow_up_id, "from_shift": "甲班", "to_shift": "丙班"})
        assert resp.json()["ok"] is False
        assert "资格" in resp.json()["message"]

    def test_cannot_handover_twice(self, client, seed_store):
        follow_up_id = _follow_up_id(client, 1)
        params = {"follow_up_id": follow_up_id, "from_shift": "甲班", "to_shift": "乙班"}
        assert client.post("/api/business/mental-care/handovers", params=params).json()["ok"] is True
        second = client.post("/api/business/mental-care/handovers", params=params).json()
        assert second["ok"] is False

    def test_handover_board_keeps_collected_interview(self, client, seed_store):
        follow_up_id = _follow_up_id(client, 1)
        resp = client.post("/api/business/mental-care/interviews", params={
            "follow_up_id": follow_up_id, "shift": "甲班",
            "content": "甲班已经收集的访谈内容", "occurred_at": "2025-11-25 09:00"})
        assert resp.json()["ok"] is True

        resp = client.post("/api/business/mental-care/handovers", params={
            "follow_up_id": follow_up_id, "from_shift": "甲班", "to_shift": "乙班"})
        data = resp.json()
        assert data["ok"] is True
        assert data["handover"]["交班内容"] == "甲班已经收集的访谈内容"
        assert data["handover"]["关联访谈ID"] == resp.json()["handover"]["关联访谈ID"]


class TestTakeoverReceipt:
    """随访接办回执。"""

    def _prepare(self, client, mental_care_id: int = 1):
        follow_up_id = _follow_up_id(client, mental_care_id)
        resp = client.post("/api/business/mental-care/handovers", params={
            "follow_up_id": follow_up_id, "from_shift": "甲班", "to_shift": "乙班"})
        return follow_up_id, resp.json()["handover"]["id"]

    def test_only_qualified_designated_shift_can_take_over(self, client, seed_store):
        follow_up_id, handover_id = self._prepare(client)

        bad_shift = client.post("/api/business/mental-care/takeovers", params={
            "handover_id": handover_id, "shift": "丙班"}).json()
        assert bad_shift["ok"] is False

        wrong_shift = client.post("/api/business/mental-care/takeovers", params={
            "handover_id": handover_id, "shift": "甲班"}).json()
        assert wrong_shift["ok"] is False

        ok = client.post("/api/business/mental-care/takeovers", params={
            "handover_id": handover_id, "shift": "乙班"}).json()
        assert ok["ok"] is True
        assert ok["receipt"]["接办班次"] == "乙班"
        assert ok["follow_up"]["状态"] == "已接办"

        again = client.post("/api/business/mental-care/takeovers", params={
            "handover_id": handover_id, "shift": "乙班"}).json()
        assert again["ok"] is False

    def test_other_elder_or_follow_up_cannot_be_merged(self, client, seed_store):
        follow_up_id, handover_id = self._prepare(client, 1)
        other_follow_up = _follow_up_id(client, 3)

        wrong_elder = client.post("/api/business/mental-care/takeovers", params={
            "handover_id": handover_id, "shift": "乙班", "elder_id": 3}).json()
        assert wrong_elder["ok"] is False

        wrong_follow_up = client.post("/api/business/mental-care/takeovers", params={
            "handover_id": handover_id, "shift": "乙班",
            "follow_up_id": other_follow_up}).json()
        assert wrong_follow_up["ok"] is False

        # 正确的这一班仍能接办，说明上面的拒绝没有误伤。
        right = client.post("/api/business/mental-care/takeovers", params={
            "handover_id": handover_id, "shift": "乙班",
            "elder_id": 8, "follow_up_id": follow_up_id}).json()
        assert right["ok"] is True

    def test_next_step_only_from_receipt_shift(self, client, seed_store):
        follow_up_id, handover_id = self._prepare(client)
        client.post("/api/business/mental-care/takeovers", params={
            "handover_id": handover_id, "shift": "乙班"})

        wrong = client.post("/api/business/mental-care/complete", params={
            "follow_up_id": follow_up_id, "shift": "甲班"}).json()
        assert wrong["ok"] is False

        right = client.post("/api/business/mental-care/complete", params={
            "follow_up_id": follow_up_id, "shift": "乙班"}).json()
        assert right["ok"] is True
        assert right["follow_up"]["状态"] == "已完成"


class TestInterviewFiling:
    """访谈送档、更正与健康档案复核。"""

    def test_late_filing_then_takeover_moves_interview_into_review(self, client, seed_store):
        follow_up_id = _follow_up_id(client, 1)
        # 甲班第一次访谈送档迟到，同时把随访交接给乙班。
        resp = client.post("/api/business/mental-care/interviews", params={
            "follow_up_id": follow_up_id, "shift": "甲班",
            "content": "第一次访谈：情绪低落，已做疏导",
            "occurred_at": "2025-11-25 09:00",
            "filing_delayed": True, "handover_to_shift": "乙班"})
        data = resp.json()
        assert data["ok"] is True
        assert data["interview"]["送档状态"] == "送档迟到"
        # 送档时还没有接办回执，健康档案不进入复核。
        assert data["review"]["是否进入复核"] is False
        assert data["review"]["复核状态"] == "不进入复核"

        handover_id = data["handover"]["id"]
        taken = client.post("/api/business/mental-care/takeovers", params={
            "handover_id": handover_id, "shift": "乙班"}).json()
        assert taken["ok"] is True
        assert len(taken["reviews"]) == 1
        review = taken["reviews"][0]
        assert review["是否进入复核"] is True
        assert review["复核状态"] == "待复核"
        assert review["回执编号"] == taken["receipt"]["回执编号"]

        # 健康档案也能按关联的接办回执查到这份访谈的复核。
        hf = client.get("/api/business/health-file/8/reviews").json()
        assert hf["ok"] is True
        assert len(hf["随访复核"]) == 1
        assert hf["随访复核"][0]["是否进入复核"] is True
        assert hf["随访复核"][0]["关联接办回执ID"] == taken["receipt"]["id"]

    def test_resubmitting_same_interview_is_correction_without_duplicate(self, client, seed_store):
        follow_up_id = _follow_up_id(client, 1)
        first = client.post("/api/business/mental-care/interviews", params={
            "follow_up_id": follow_up_id, "shift": "甲班",
            "content": "访谈原文", "occurred_at": "2025-11-25 09:00"}).json()
        interview_id = first["interview"]["id"]

        second = client.post("/api/business/mental-care/interviews", params={
            "follow_up_id": follow_up_id, "shift": "甲班",
            "interview_id": interview_id,
            "content": "访谈原文（更正）", "occurred_at": "2025-11-25 09:00"}).json()
        assert second["ok"] is True
        assert second["interview"]["id"] == interview_id
        assert second["interview"]["状态"] == "已更正"
        assert second["interview"]["提交次数"] == 2

        # 另起一份相同内容的送档会命中同一次访谈，而不是新增。
        third = client.post("/api/business/mental-care/interviews", params={
            "follow_up_id": follow_up_id, "shift": "甲班",
            "content": "访谈原文（更正）", "occurred_at": "2025-11-25 09:00"}).json()
        assert third["interview"]["id"] == interview_id

        reviews = client.get("/api/business/health-file/8/reviews").json()
        assert len(reviews["随访复核"]) == 1

    def test_interview_cannot_merge_another_elder_health_file(self, client, seed_store):
        follow_up_id = _follow_up_id(client, 1)
        resp = client.post("/api/business/mental-care/interviews", params={
            "follow_up_id": follow_up_id, "shift": "甲班",
            "content": "跨老人合并尝试", "health_file_id": 3}).json()
        assert resp["ok"] is False
        assert "同一位老人" in resp["message"]

    def test_interview_from_non_owning_shift_rejected(self, client, seed_store):
        follow_up_id = _follow_up_id(client, 1)
        resp = client.post("/api/business/mental-care/interviews", params={
            "follow_up_id": follow_up_id, "shift": "乙班", "content": "乙班越权送档"}).json()
        assert resp["ok"] is False


class TestHealthReview:
    """健康档案复核判定。"""

    def test_pending_follow_up_stays_with_qualified_shift(self, client, seed_store):
        follow_up_id = _follow_up_id(client, 1)
        # 甲班送出访谈但没有交接，随访仍留给有资格的一班补做。
        resp = client.post("/api/business/mental-care/interviews", params={
            "follow_up_id": follow_up_id, "shift": "甲班", "content": "待补做的访谈"}).json()
        assert resp["ok"] is True
        assert resp["follow_up"]["待补做"] is True
        assert resp["review"]["是否进入复核"] is False

        pending = client.get("/api/business/mental-care/follow-ups",
                             params={"shift": "甲班", "pending_only": True}).json()
        ids = [item["id"] for item in pending["items"]]
        assert follow_up_id in ids

    def test_review_endpoint_recomputes_from_receipt(self, client, seed_store):
        follow_up_id = _follow_up_id(client, 1)
        created = client.post("/api/business/mental-care/interviews", params={
            "follow_up_id": follow_up_id, "shift": "甲班",
            "content": "甲班访谈"}).json()
        interview_id = created["interview"]["id"]
        assert created["review"]["复核状态"] == "不进入复核"

        handover = client.post("/api/business/mental-care/handovers", params={
            "follow_up_id": follow_up_id, "from_shift": "甲班", "to_shift": "乙班"}).json()
        client.post("/api/business/mental-care/takeovers", params={
            "handover_id": handover["handover"]["id"], "shift": "乙班"})

        review = client.get(f"/api/business/mental-care/interviews/{interview_id}/review").json()
        assert review["ok"] is True
        assert review["review"]["复核状态"] == "待复核"
