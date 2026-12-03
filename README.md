# 案例归因台

本地文本分类模型根据标注案例判断问题归属类别，展示判断依据，并将低置信度预测交给人工复核。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 案例登记 | `case` | 案例 | 案例描述、收集渠道、收件日期 |
| 分类树 | `category` | 类别 | 类别名称、父级类别、判定说明 |
| 标注样本 | `annotation` | 标注样本 | 案例编号、标注类别、标注人员 |
| 模型版本 | `model` | 模型版本 | 版本号、训练日期、训练样本数 |
| 预测结果 | `prediction` | 预测结果 | 案例编号、预测类别、置信度 |
| 置信度规则 | `confidence` | 置信度规则 | 规则名称、最低阈值、适用类别 |
| 人工复核 | `review` | 人工复核 | 预测编号、复核人员、复核意见 |
| 纠错反馈 | `feedback` | 纠错反馈 | 预测编号、错误说明、正确类别 |
| 性能指标 | `metric` | 性能指标 | 指标名称、当前值、基线值 |
| 实体提取 | `entity` | 实体提取 | 案例编号、实体名称、实体类型 |
| 关键词映射 | `keyword` | 关键词映射 | 关键词、映射类别、权重系数 |
| 批量处理 | `batch` | 批量处理 | 任务名称、案例数量、开始时间 |
| 数据来源 | `source` | 数据来源 | 来源名称、来源类型、接入方式 |
| 导出报告 | `export` | 导出报告 | 报告名称、时间范围、包含类别 |
| 审计追踪 | `audit` | 审计追踪 | 操作时间、操作类型、操作人员 |
| 阈值配置 | `threshold` | 阈值配置 | 配置名称、阈值参数、生效范围 |
| 重训触发 | `retrain` | 重训触发 | 触发原因、触发时间、新增样本数 |
| 对比视图 | `comparison` | 对比视图 | 对比名称、版本A、版本B |
| 标签建议 | `tag` | 标签建议 | 案例编号、建议标签、关联案例 |
| 超时提醒 | `overdue` | 超时提醒 | 案例编号、超时时长、提醒次数 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 复核证据联（S11）

预测结果可回看「分数来自哪些原句、当时命中哪些词、启用哪版词表与模型」。
新增独立子系统 `app/evidence/`（SQLite 库 `backend/runtime/evidence.sqlite3`）与
专用路由 `/api/evidence-chain/*`，前端页面为侧边栏「复核证据联」（`/evidence`），
并在「预测结果」行提供`证据回放`、「人工复核」行提供`复核证据联`入口。

核心不变量：证据联在预测出具时冻结 `原分 + 命中字句 + 词条权重 + 词表快照 + 模型版本`；
案例改稿后按句子内容锚点（文本哈希）重新定位老句；词表换版、分批退回旧词条、
重算分数都只产生对照与新联，**重算的 73 不能覆盖已出具的原分 81**；
已领取证据在换版中断/离线期间仍可回放，缺件可「退回补齐/错配退回」，原联始终可查。

标准场景数据：售后案例 `CASE-AFTER-01` 的原句在旧词表 `WL-AFTER-V1` +
`售后文本分类模型 v2.1` 下原分 **81**（基数 18 + 权重合计 63）；
更正词表 `WL-AFTER-V2` 退回误收词条「不处理」(权重 8) 后同句重算 **73**；
在原句前增补中性补充段后，改稿新预测仍为 **73**。

主要接口：

| 方法与路径 | 作用 |
| --- | --- |
| `GET /api/evidence-chain/bootstrap` | 一次性读取场景：案例、词表、模型、证据联、领取、复核、退回、时间线 |
| `GET /api/evidence-chain/links/{code}/replay` | 回放：原分、命中原句（高亮）、命中词与权重、词表/模型快照、改稿后定位、73 对照、缺件 |
| `GET /api/evidence-chain/links/{code}/completeness` | 证据包完整性与缺少的证明项 |
| `POST /api/evidence-chain/links/{code}/claim` | 分析员领取证据联 |
| `POST /api/evidence-chain/links/{code}/packets/receive` | 登记 `fragments`（片段包）/ `score`（分数回包）送达 |
| `POST /api/evidence-chain/cases/{key}/revise` | 案例改稿（`paragraph` 增补 / `text` 全文 / `insert_before_anchor`） |
| `GET/POST /api/evidence-chain/vocabularies`、`/switch`、`/switch/resume`、`/return-batch` | 词表版本、换版（可 `interrupt`）、续跑与分批退回旧词条 |
| `POST /api/evidence-chain/predictions` | 按当前/指定词表发起新预测并自动建立新证据联 |
| `GET /api/evidence-chain/reviews/{code}/detail` | 人工复核详情：已领片段 + 关联证据与原分 |
| `POST /api/evidence-chain/reviews/{code}/return` | 错配退回 / 退回补齐，原联保留可查 |
| `POST /api/evidence-chain/scenario/reset` | 重置为标准演练场景 |

同一批证据联也通过通用资源路由暴露为 `evidence` 模块：
`GET /api/evidence`、`GET /api/evidence/{id}`（含 replay）、
`POST /api/evidence/{id}/actions`（动作：`领取证据`、`回放证据`、`片段送达`、
`分数回包`、`退回证据`、`退回补齐`）。

