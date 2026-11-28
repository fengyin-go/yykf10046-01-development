"""性能指标领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class MetricService(BaseModuleService):
    MODULE = "metric"
    ENTITY = "性能指标"
    OPERATION_TERM = "确认指标"
    ACTION_HOLD = None
    LIST_FIELDS = ["指标名称", "当前值", "基线值", "记录日期", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["指标名称", "当前值", "基线值"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认指标": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
