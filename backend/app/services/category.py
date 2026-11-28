"""分类树领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class CategoryService(BaseModuleService):
    MODULE = "category"
    ENTITY = "类别"
    OPERATION_TERM = "确认类别"
    ACTION_HOLD = None
    LIST_FIELDS = ["类别名称", "父级类别", "判定说明", "优先级", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["类别名称", "父级类别", "判定说明"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认类别": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
