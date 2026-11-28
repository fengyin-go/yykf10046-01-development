"""标注样本领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class AnnotationService(BaseModuleService):
    MODULE = "annotation"
    ENTITY = "标注样本"
    OPERATION_TERM = "确认标注"
    ACTION_HOLD = None
    LIST_FIELDS = ["案例编号", "标注类别", "标注人员", "标注日期", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["案例编号", "标注类别", "标注人员"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认标注": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
