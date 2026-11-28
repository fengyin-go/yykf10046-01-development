"""导出报告领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ExportService(BaseModuleService):
    MODULE = "export"
    ENTITY = "导出报告"
    OPERATION_TERM = "确认导出"
    ACTION_HOLD = None
    LIST_FIELDS = ["报告名称", "时间范围", "包含类别", "导出格式", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["报告名称", "时间范围", "包含类别"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认导出": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
