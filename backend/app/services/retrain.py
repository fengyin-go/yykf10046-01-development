"""重训触发领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class RetrainService(BaseModuleService):
    MODULE = "retrain"
    ENTITY = "重训触发"
    OPERATION_TERM = "确认重训"
    ACTION_HOLD = None
    LIST_FIELDS = ["触发原因", "触发时间", "新增样本数", "执行状态", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["触发原因", "触发时间", "新增样本数"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认重训": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
