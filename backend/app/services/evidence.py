"""复核证据联的通用资源服务适配。

证据联的领域逻辑在 app.evidence.repository 中（独立 SQLite 库 + 专用路由
/api/evidence-chain）。这里把证据联适配到既有统一资源路由：
- GET  /api/evidence            证据联清单（分页/过滤）
- GET  /api/evidence/{id}       按链路 rowid 取联（含完整回放）
- POST /api/evidence/{id}/actions  领取/送达/退回等中文动作
"""
from __future__ import annotations

from typing import Any

from app.evidence.repository import EvidenceError, evidence_store
from app.services.base import BaseModuleService


class EvidenceModuleService(BaseModuleService):
    MODULE = "evidence"
    ENTITY = "复核证据联"
    LIST_FIELDS = [
        "联编号", "预测编号", "案例编号", "预测类别", "原分",
        "模型版本", "词表版本", "证据状态", "领取人", "登记编号", "负责人", "附注",
    ]
    REQUIRED_FIELDS: list[str] = []
    STATUS_ORDER = ["复核中", "已退回", "已确认"]
    ACTION_RULES: dict[str, str] = {}
    NEGATIVE_ACTIONS = ["退回证据", "错配退回", "退回补齐"]

    @staticmethod
    def _to_row(link: dict[str, Any]) -> dict[str, Any]:
        status = link.get("status", "复核中")
        return {
            "id": link["id"],
            "status": status,
            "pending": status not in ("已确认",),
            "abnormal": status == "已退回",
            "联编号": link["link_code"],
            "预测编号": link["pred_code"],
            "案例编号": link["case_key"],
            "预测类别": link["category"],
            "原分": link["original_score"],
            "模型版本": link["model_version"],
            "词表版本": f'{link["vocab_name"]}（{link["vocab_version"]}）',
            "证据状态": status,
            "领取人": link.get("analyst") or "",
            "登记编号": link["link_code"],
            "负责人": link.get("analyst") or "",
            "附注": (
                f'原分 {link["original_score"]}；模型 {link["model_version"]}；'
                f'出具词表 {link["vocab_version"]}；复核 {link.get("review_status") or "未建单"}'
            ),
            "link_code": link["link_code"],
            "received_parts": link.get("received_parts", []),
        }

    def _code_for_id(self, entry_id: int) -> str:
        for link in evidence_store.list_links():
            if int(link["id"]) == int(entry_id):
                return link["link_code"]
        raise EvidenceError(f"复核证据联 {entry_id} 不存在", 404)

    def list_entries(
        self,
        *,
        filters: dict[str, str] | None = None,
        keyword: str | None = None,
        status: str | None = None,
        page: int = 1,
        size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        rows = [self._to_row(link) for link in evidence_store.list_links()]
        for field, expected in (filters or {}).items():
            if field in self.LIST_FIELDS:
                rows = [r for r in rows if expected.casefold() in str(r.get(field, "")).casefold()]
        if keyword:
            field = self.LIST_FIELDS[0]
            rows = [r for r in rows if keyword.casefold() in str(r.get(field, "")).casefold()]
        if status:
            rows = [r for r in rows if r.get("status") == status or r.get("证据状态") == status]
        total = len(rows)
        start = (page - 1) * size
        return rows[start:start + size], total

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        try:
            code = self._code_for_id(entry_id)
        except EvidenceError:
            return None
        row = self._to_row(next(l for l in evidence_store.list_links() if l["link_code"] == code))
        row["replay"] = evidence_store.replay(code)
        return row

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        # 通用登记入口映射为「发起新预测」；证据联由计分流程自动建立。
        try:
            result = evidence_store.create_prediction({
                "case_key": values.get("案例编号") or values.get("case_key"),
                "text": values.get("文本") or values.get("案例描述") or values.get("text"),
                "category": values.get("预测类别") or values.get("category"),
                "vocab_version": values.get("词表版本") or values.get("vocab_version"),
                "analyst": values.get("负责人") or values.get("analyst"),
            })
        except EvidenceError as exc:
            return None, [str(exc)]
        return {"id": 0, "status": "复核中", "联编号": result["link_code"],
                "登记编号": result["link_code"], "原分": result["prediction"]["score"]}, []

    def run_action(self, entry_id: int, action: str, remark: str = "") -> tuple[dict[str, Any] | None, str]:
        # 证据联有独立仓储与事务边界，不走基类的主仓 store.edit。
        try:
            code = self._code_for_id(entry_id)
        except EvidenceError as exc:
            return None, str(exc)

        try:
            if action in ("领取证据", "领取"):
                result = evidence_store.claim_link(code, analyst=remark or None)
                return self.get_entry(entry_id), f"复核证据联 {code} 已领取（{result['claim']['analyst']}）"
            if action in ("回放证据", "证据回放", "回放"):
                entry = self.get_entry(entry_id)
                return entry, f"复核证据联 {code} 回放已生成：原分 {entry['原分']}"
            if action in ("片段送达", "登记片段", "片段包送达"):
                result = evidence_store.receive_packet(code, "fragments")
                return self.get_entry(entry_id), f"片段包已送达 {code}：{result['delivery']['message']}"
            if action in ("分数送达", "登记分数", "分数回包", "分数回包送达"):
                result = evidence_store.receive_packet(code, "score")
                return self.get_entry(entry_id), f"分数回包已送达 {code}：{result['delivery']['message']}"
            if action in ("退回证据", "错配退回", "退回补齐"):
                detail = evidence_store.review_detail(link_code=code)
                review_code = detail["review"]["review_code"]
                kind = "退回补齐" if action == "退回补齐" else "错配退回"
                reason = remark.strip() or f"人工复核对 {code} 确认{kind}，原联保留可查"
                result = evidence_store.return_evidence(review_code, reason, kind)
                return self.get_entry(entry_id), result["message"]
        except EvidenceError as exc:
            return None, exc.message
        return None, f"动作「{action}」不属于{self.MODULE}可执行范围"
