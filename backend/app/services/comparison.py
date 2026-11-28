"""对比视图领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ComparisonService(BaseModuleService):
    MODULE = "comparison"
    ENTITY = "对比视图"
    OPERATION_TERM = "确认对比"
    ACTION_HOLD = None
    LIST_FIELDS = ["对比名称", "版本A", "版本B", "指标差异", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["对比名称", "版本A", "版本B"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认对比": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
