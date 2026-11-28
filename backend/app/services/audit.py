"""审计追踪领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class AuditService(BaseModuleService):
    MODULE = "audit"
    ENTITY = "审计追踪"
    OPERATION_TERM = "确认审计"
    ACTION_HOLD = None
    LIST_FIELDS = ["操作时间", "操作类型", "操作人员", "影响范围", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["操作时间", "操作类型", "操作人员"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认审计": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
