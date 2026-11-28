"""关键词映射领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class KeywordService(BaseModuleService):
    MODULE = "keyword"
    ENTITY = "关键词映射"
    OPERATION_TERM = "确认关键词"
    ACTION_HOLD = None
    LIST_FIELDS = ["关键词", "映射类别", "权重系数", "匹配模式", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["关键词", "映射类别", "权重系数"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认关键词": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
