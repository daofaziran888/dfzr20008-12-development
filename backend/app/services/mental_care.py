"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class MentalCareService(BaseModuleService):
    MODULE = "mental_care"
    ENTITY = "关怀记录"
    OPERATION_TERM = "记录关怀"
    LIST_FIELDS = ["对象", "评估工具", "主要情绪", "干预方式", "跟进提示", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["对象", "评估工具", "主要情绪"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"记录关怀": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = []
