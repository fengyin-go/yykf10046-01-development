"""业务路由汇总：通用资源路由 + 复核证据联专用路由，由领域服务完成分派。"""
from __future__ import annotations

from app.routers import evidence_chain, resource

ROUTERS = [evidence_chain, resource]
