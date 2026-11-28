"""批量处理领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class BatchService(BaseModuleService):
    MODULE = "batch"
    ENTITY = "批量处理"
    OPERATION_TERM = "确认批次"
    ACTION_HOLD = None
    LIST_FIELDS = ["任务名称", "案例数量", "开始时间", "完成状态", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["任务名称", "案例数量", "开始时间"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认批次": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
