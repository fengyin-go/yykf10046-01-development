"""纠错反馈领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class FeedbackService(BaseModuleService):
    MODULE = "feedback"
    ENTITY = "纠错反馈"
    OPERATION_TERM = "确认纠错"
    ACTION_HOLD = None
    LIST_FIELDS = ["预测编号", "错误说明", "正确类别", "纠正日期", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["预测编号", "错误说明", "正确类别"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认纠错": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
