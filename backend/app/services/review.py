"""人工复核领域服务：复核确认后最终类别回写关联预测，纠错触发标注更新。

复核页的「退回证据」动作会联动复核证据联子系统：把错配证据退回补齐，
但证据联本身保留、仍可回放查询（重算的 73 不能覆盖已出具的原分 81）。
"""
from __future__ import annotations

from typing import Any

from app.evidence.repository import EvidenceError, evidence_store
from app.services.base import BaseModuleService
from app.store import store


class ReviewService(BaseModuleService):
    MODULE = "review"
    ENTITY = "人工复核"
    OPERATION_TERM = "确认复核"
    LIST_FIELDS = ["预测编号", "复核人员", "复核意见", "最终类别", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["预测编号", "复核人员", "复核意见"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认复核": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录", "退回证据"]

    def find_prediction(self, pred_id: str) -> dict[str, Any] | None:
        """按案例编号查找关联预测记录。"""
        for row in store.rows("prediction"):
            if str(row.get("案例编号", "")) == pred_id:
                return row
        return None

    def _run_action(self, entry_id: int, action: str, remark: str = "") -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"

        if action == "退回证据":
            link_code = str(entry.get("证据联") or "")
            review_code = str(entry.get("登记编号") or "")
            reason = (remark or "").strip() or (
                f"人工复核确认证据错配（复核人 {entry.get('复核人员', '未知')}），退回补齐后再核对"
            )
            try:
                result = evidence_store.return_evidence(
                    review_code or link_code, reason, "错配退回")
            except EvidenceError as exc:
                return None, exc.message
            entry["status"] = "已撤回"
            entry["pending"] = False
            entry["abnormal"] = True
            entry["证据退回"] = f"错配退回：{reason}"
            entry["证据联状态"] = "已退回但原联仍可查"
            return entry, result["message"]

        target = self.ACTION_RULES.get(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"
        if target == "已确认":
            pred = self.find_prediction(str(entry.get("预测编号", "")))
            if pred is None:
                return None, f"未找到预测编号 {entry.get('预测编号')} 的关联预测"
            pred["status"] = "已确认"
        entry["status"] = target
        entry["pending"] = target not in ("已确认", self.STATUS_ORDER[-1])
        entry["abnormal"] = action in self.NEGATIVE_ACTIONS
        return entry, f"{self.ENTITY}已{action}"
