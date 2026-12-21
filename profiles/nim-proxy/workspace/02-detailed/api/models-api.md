# API 设计 — models（模型目录与精选）

| 属性 | 值 |
|------|-----|
| 模块 | models（管理端目录治理 + 客户端 /v1/models 精选/回退） |
| 版本 | v1.0 |
| 日期 | 2026-12-21 |
| 规约依据 | python-fastapi `backend-02-api-conventions.md`（{stack.api_spec}）+ react-vite-web `frontend-specs`（{stack.specs}） |
| 上游设计 | PRD prd-models.md v1.0（F-1~F-4）；领域模型 domain-model.md v1.1 Models 域 |

## 1. 模块设计概述

### 1.1 业务背景及目标
客户端工具（cc-switch/Codex/Claude Code）经 GET /v1/models 取模型列表，现状透传 NIM 全目录混有 EOL/端点不提供模型。本模块提供管理端目录治理（拉取/探测/精选）与客户端精选应答，使客户端可见模型与实际可用模型一致；精选为空回退透传保持兼容。

### 1.2 边界说明
- 做：目录台账（列表/刷新对齐）、单模型探测快照、精选维护、客户端 /v1/models 精选/回退。
- 不做：按客户端 key 分配子集、模型配额限流、定时自动刷新、模型级路由亲和、目录自动删除、改动现有 relay/anthropic/responses 翻译行为。

### 1.3 设计决策
| 决策点 | 选择 | 理由 |
|--------|------|------|
| 接口风格 | REST + 真实状态码 + 统一错误体 | 栈规约 §1~§4，与 api-admin.md 一致 |
| 目录列表不分页 | 全量数组（同 upstream-keys 先例） | 目录千级以下（~32 条），分页无收益；筛选用查询参数 |
| 客户端 /v1/models 归属 | Relay catch-all 内拦截 `models` 段优先处理（C-01-06），其余 `/v1/*` 照旧透传 | OpenAI 路径约定在透传域，不适用管理路径规约（栈规约 §1 透传豁免）；保留前缀清单不变 |
| 探测失败语义 | 401/403/429/超时 → HTTP 200 + probe_status=probe_error（不覆盖快照） | PRD R-11：区分"模型不可用"与"密钥/限速问题" |
| 精选保存语义 | PUT 全量覆盖集合，幂等 | PRD T8 集合覆盖式更新；并发行按最后写入 |
| fail-open | 精选读取仓储异常 → 回退透传全目录（200） | 客户端可用性优先（PRD 待复核 1） |
| 主键/时间/错误码 | TEXT(32) uuid4().hex；ISO 8601 UTC；snake_case 错误码集中 services/errors.py | 栈规约 §8/§10 |
| MQ/审批/工作流 | N/A | 本栈无消息队列与审批 |

### 1.4 领域对象总览
| 对象 | 角色 | 功能类型 | 接口承载 |
|------|------|---------|---------|
| ModelCatalogEntry | 聚合根（台账） | 主数据类（selected 开关）+ 台账查询 | GET 列表 / POST refresh / POST probe / PUT selection |
| ProbeSnapshot | 值对象（内嵌） | — | 随 CatalogModelVo / CatalogProbeVo 返回 |
| UpstreamKey / RequestLog | 关联领域对象（Admin 域） | — | ID 引用（probe_key_id；遥测派生） |

### 1.5 上下文映射
Relay → Models：OHS+ACL（C-01-06 经仓储读精选集合，不持有 Models 模型）。Models → Admin：ID 引用 UpstreamKey（取钥）、只读聚合 RequestLog（遥测可用性）。Models → NIM：ACL（目录响应翻译）+ 遵奉者（探测走 OpenAI 协议）。

## 2. 跨聚合根设计
N/A — 单聚合根（ModelCatalogEntry）；对 UpstreamKey/RequestLog 仅 ID 引用（见 1.5），无跨聚合根不变量。

## 3. 应用/基础设施层设计

### 3.1 接口规范
- 基础路径：管理 `/api/v1/admin/models*`（Owner）；客户端 `GET /v1/models`（现有 `/v1/{path}` catch-all 前段拦截 `models`，其余照旧透传）
- 方法语义：列表 GET 200（全量数组）；动作 POST 200（refresh/probe）；子资源全量更新 PUT 200（selection）；客户端 /v1/models 为透传域端点，成功 200 上游原样/精选构造体，鉴权失败 401 沿用现状
- 保留前缀清单不变：`/api`、`/admin`、`/health`、`/static`（/v1/models 拦截发生在 /v1 通配内部，不新增保留前缀）
- 管理路由挂 `Depends(require_admin)`（沿用 admin.py 先例）；凭据恒定时间比较

### 3.2 统一错误体与全局唯一错误码
错误体同栈规约 §4（`{error:{code,message,details[]}}`），code 集中定义于 `app/services/errors.py` 经 `app/api/errors.py` 映射，禁止端点裸写。

**本模块错误码全局唯一表**（全仓设计文档核对无重复占用）：

| 状态码 | code | 含义 | 触发接口 | 新增/沿用 |
|--------|------|------|---------|----------|
| 401 | unauthorized | 管理令牌/客户端密钥缺失或无效 | 全部管理接口；GET /v1/models（enforced） | 沿用 admin |
| 404 | not_found | 指定 upstream_key_id 不存在 | refresh / probe | 沿用 admin |
| 404 | model_not_found | 目录条目（id）不存在 | probe / selection（单查时） | **新增** |
| 409 | upstream_keys_empty | 无启用的上游密钥可取用 | refresh / probe | **新增** |
| 422 | validation_error | 参数校验失败（Pydantic/格式） | 全部管理接口 | 沿用 admin |
| 422 | selection_invalid_model | 精选集合含未知条目 id，整批拒绝 | PUT selection | **新增** |
| 500 | internal_error | 内部错误 | 全部 | 沿用 admin |
| 503 | upstream_unavailable | 上游目录拉取失败（超时/非 2xx/响应非法） | refresh | 沿用 admin（同义复用：上游不可用） |

> 探测的上游失败**不是** HTTP 错误：probe 接口对 401/403/429/超时/网络错返回 200 + `probe_status=probe_error`（业务结果，见 4.2）。

### 3.3 权限模型
| 角色 | 操作权限 |
|------|---------|
| Owner（ADMIN_TOKEN/会话） | /api/v1/admin/models* 全部 |
| ApiClient（客户端密钥，enforced） | GET /v1/models |
| 公开（relay_only 纯透传模式） | GET /v1/models（Authorization 原样转发，现状） |
数据权限：单管理员无行级隔离；精选全局作用域（不分客户端 key）。

### 3.4 公共规范
- 枚举引用（{conv.enum_pool} 04-business-enum.md）：`probe_status`（unprobed/available/unavailable/probe_error，本次 D3 引用定稿）、`auth_mode`（enforced/relay_only，沿用）；均以 string code 传输（栈规约 §8），定义于 `app/schemas/catalog.py`（StrEnum）
- 时间：ISO 8601 UTC（...Z）；SQLite 存 UTC ISO 文本
- 不分页说明：目录列表/精选均为全量数组（千级以下），PageVo 不适用本模块（栈规约 §5 分页用于台账大数据集，此处注明豁免理由）
- 配置项：无新增 env（沿用 NIM_UPSTREAM、NVIDIA_API_KEYS）；目录缓存 TTL 未引入（PRD 待复核 4，留后续）

## 4. 聚合根详细设计

### 4.1 ModelCatalogEntry（主数据类 + 台账查询）

**表 np_model_catalog**（迁移 `003_model_catalog.sql`，服务器与 D1 共用）
| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| id | TEXT(32) | PK | uuid4().hex |
| model | TEXT | NOT NULL，UNIQUE | 上游模型标识（幂等对齐键） |
| owned_by | TEXT | NULL | 上游元数据（构造精选响应 data[].owned_by） |
| upstream_created | INTEGER | NULL | 上游元数据 created（epoch 秒，构造 data[].created） |
| selected | INTEGER | NOT NULL DEFAULT 0 | 精选开关 0/1 |
| probe_status | TEXT | NOT NULL DEFAULT 'unprobed' | 枚举 probe_status |
| probe_latency_ms | INTEGER | NULL | 探测延迟（available 时非空） |
| probed_at | TEXT | NULL | 快照时间 |
| probe_key_id | TEXT(32) | NULL | 探测所用上游密钥（Admin.UpstreamKey ID 引用） |
| probe_note | TEXT | NULL | 探测未决原因简述（probe_error 时），D3 细化新增列 |
| first_seen_at | TEXT | NOT NULL | 首次出现在上游目录 |
| last_seen_at | TEXT | NOT NULL | 最近一次出现在上游目录（消失标记=刷新时未出现，派生展示） |
| created_at / updated_at | TEXT | NOT NULL | 标准字段 |

索引：`UNIQUE(model)`、`idx_model_catalog_selected(selected)`（精选读取）。
审计字段（created_by 等）省略：单管理员场景（栈规约 §10 允许，注明）。

**不变量**：model 唯一非空；selected∈{0,1}；probe_status∈枚举池 probe_status；available 时 probe_latency_ms/probed_at 非空；probe_key_id 存在时必须为已启用 UpstreamKey 的 id；刷新对齐不删除条目（消失仅标记）。
**冗余字段完整性**：响应内 `probe_key_label` 由 probe_key_id join np_upstream_key 派生（不落库，读时拼装，溯源 UpstreamKey.label）；`telemetry.*` 由 np_request_log 按 model 聚合派生（P2，不落库）。

**状态**：probe_status：unprobed → available/unavailable/probe_error（首次探测）；available/unavailable → 任意（重测覆盖）；probe_error → available/unavailable（换 key 重测）。selected：布尔开关，手动。无删除终态。

### 4.2 接口设计

**接口清单**
| 接口 | 方法 | 路径 | 权限 | 说明 |
|------|------|------|------|------|
| 目录列表 | GET | /api/v1/admin/models | Owner | 全量+筛选+遥测派生 |
| 刷新目录 | POST | /api/v1/admin/models/refresh | Owner | 资源级动作（无 id，取钥拉取对齐） |
| 可用性探测 | POST | /api/v1/admin/models/{id}/probe | Owner | 单模型最小请求快照 |
| 精选保存 | PUT | /api/v1/admin/models/selection | Owner | 全量覆盖，幂等 |
| 客户端模型列表 | GET | /v1/models | ApiClient/公开 | 精选构造或回退透传 |

**CatalogQueryAo**（GET /api/v1/admin/models 查询参数，全部可选）
`probe_status?: probe_status`；`selected?: bool`；`keyword?: str(≤128)`（model 子串匹配）

**CatalogModelVo**
```json
{
  "id": "e1…", "model": "meta/llama-3.3-70b-instruct",
  "owned_by": "nvidia", "upstream_created": 1735689600,
  "selected": true,
  "probe_status": "available", "probe_latency_ms": 812, "probed_at": "2026-12-21T08:00:00Z",
  "probe_key_id": "k1…", "probe_key_label": "主用钥", "probe_note": null,
  "first_seen_at": "2026-12-20T03:00:00Z", "last_seen_at": "2026-12-21T08:00:00Z",
  "created_at": "…", "updated_at": "…",
  "telemetry": { "requests": 120, "errors": 3, "last_status": 200, "last_seen_at": "2026-12-21T07:59:00Z" }
}
```
`telemetry` 为最近 7 天按 model 的请求聚合（尽力统计，P2 派生；窗口天数常量，服务端定义）。

**CatalogRefreshAo**：`{ "upstream_key_id": "k1…" }`（可选；缺省取一把启用密钥）
**CatalogRefreshVo**：`{ "total": 32, "added": 2, "marked_missing": 1, "refreshed_at": "…Z", "upstream_key_id": "k1…" }`
业务规则：以 model 幂等 upsert；新模型补入 first_seen_at=now；已存在更新 last_seen_at/owned_by/upstream_created；本次未出现者仅标记（last_seen_at 不动，由前端按 last_seen_at < refreshed_at 展示消失）；**selected 与探测快照一律不动**；非法条目（缺 id）丢弃并计入告警日志，不判失败。
校验：upstream_key_id 提供时存在性 → 404 not_found；无启用密钥 → 409 upstream_keys_empty；上游失败 → 503 upstream_unavailable（台账不动）。

**CatalogProbeAo**：`{ "upstream_key_id": "k1…" }`（可选）
**CatalogProbeVo**：`{ "id": "e1…", "model": "…", "probe_status": "available", "probe_latency_ms": 812, "probed_at": "…Z", "probe_key_id": "k1…", "probe_note": null }`
业务规则：对 `{upstream}/v1/chat/completions` 发最小对话请求（极小 max_tokens，非流式）并计时；2xx → available；410/404 → unavailable（note=上游状态码）；401/403/429/超时/网络错 → probe_error（note=原因简述，**不覆盖**既有快照中 available/unavailable 的延迟与时间以外字段——probe_error 只更新 probe_status/probe_note，保留上次成功探测的 latency/probed_at）；结果覆盖写快照（重测幂等）。
校验：id 存在 → 否则 404 model_not_found；upstream_key_id 存在性 → 404 not_found；无启用密钥 → 409 upstream_keys_empty。

**SelectionSaveAo**：`{ "ids": ["e1…", "e2…"] }`（条目 id 全量集合；允许空数组=清空精选，触发客户端回退）
**SelectionVo**：`{ "selected_count": 12, "updated_at": "…Z" }`
业务规则：全量覆盖式更新 selected；空集合法（回退语义）；未知 id → 422 selection_invalid_model **整批拒绝**（不部分保存）；成功后精选即时生效（客户端读同库）。
校验：ids 元素为 32 位小写十六进制 → 否则 422 validation_error。

**GET /v1/models（客户端，C-01-06）**
- 成功（精选非空）200，本服务构造 OpenAI 格式：
```json
{ "object": "list", "data": [ { "id": "meta/llama-3.3-70b-instruct", "object": "model", "created": 1735689600, "owned_by": "nvidia" } ] }
```
  data 仅含 selected=1 条目，按 model 升序；created=upstream_created（缺失时 0）、owned_by（缺失时 "nvidia"）。
- 精选为空或精选读取仓储异常（fail-open，PRD 待复核 1）→ 回退透传上游全目录（原样字节，走 C-01-03/C-01-04 现有链）。
- 鉴权：沿用现状（auth_mode=enforced 校验客户端密钥失败 401 unauthorized；relay_only 原样转发）。
- 不硬拒：本端点行为不影响对话请求的模型路由（仍按现状轮换转发）。
- 错误码：401 unauthorized（沿用）；无其他新增。

**服务方法规格（CatalogService，app/services/catalog.py）**
| 方法 | 输入 | 输出 | 依赖 |
|------|------|------|------|
| list_catalog(filters) | CatalogQueryAo | list[CatalogModelVo] | 仓储 list_model_catalog/model_telemetry_stats + UpstreamKey 标签 join |
| refresh_catalog(ao) | CatalogRefreshAo | CatalogRefreshVo | 仓储（取钥/目录 upsert）+ HttpClient |
| probe_model(entry_id, ao) | id, CatalogProbeAo | CatalogProbeVo | 仓储（取钥/写快照）+ HttpClient 计时 |
| save_selection(ao) | SelectionSaveAo | SelectionVo | 仓储 set_model_selection + 存在性校验 |
| curated_models()（内部） | — | list[dict]（model/owned_by/upstream_created） | 仓储 list_selected_models（供 Relay C-01-06，OHS） |

**仓储契约新增（app/repositories/base.py Protocol 扩展，SQLite/D1 双实现）**
`list_model_catalog()` / `get_model_catalog(id)` / `upsert_model_catalog(entries)->(added,marked_missing)` / `set_model_selection(ids)->int` / `record_probe(id, snapshot)` / `list_selected_models()` / `count_selected_models()` / `model_telemetry_stats()`

**领域事件与集成**：N/A（本栈无 MQ，栈规约 §10 映射口径）；跨域调用仅上述仓储接口与出站 HTTP（经 P-02-02 HttpClient，Workers 走 workers.fetch，ADR-010）。

## 5. 模块清单汇总

### 5.1 对外服务清单
| 服务 | 接口 |
|------|------|
| 管理台目录治理 REST | /api/v1/admin/models*（4 接口，上表） |
| 精选集合读取（内部，Relay C-01-06 消费） | 仓储 list_selected_models() / count_selected_models() |
| 客户端模型列表 | GET /v1/models（精选构造或回退透传） |

### 5.2 SQL 清单 / DDL
新增表 `np_model_catalog`（字段见 4.1）；迁移文件 `003_model_catalog.sql`：

```sql
-- 003_model_catalog.sql — models 模型目录与精选（服务器 SQLite 与 Workers D1 共用）
CREATE TABLE IF NOT EXISTS np_model_catalog (
    id                TEXT PRIMARY KEY,
    model             TEXT NOT NULL,
    owned_by          TEXT,
    upstream_created  INTEGER,
    selected          INTEGER NOT NULL DEFAULT 0,
    probe_status      TEXT NOT NULL DEFAULT 'unprobed',
    probe_latency_ms  INTEGER,
    probed_at         TEXT,
    probe_key_id      TEXT(32),
    probe_note        TEXT,
    first_seen_at     TEXT NOT NULL,
    last_seen_at      TEXT NOT NULL,
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_model_catalog_model ON np_model_catalog (model);
CREATE INDEX IF NOT EXISTS idx_model_catalog_selected ON np_model_catalog (selected);
```

落地方式：`app/repositories/migrations/003_model_catalog.sql` 与 `workers/migrations/003_model_catalog.sql` 同步放置；服务器经 `migrate()` 顺序应用；Workers 走 `wrangler migrations`（已知约束：D1 `.exec` 多行 DDL 不可用）。

## 6. 更新记录

| 版本 | 日期 | 变更类型 | 说明 |
|------|------|---------|------|
| v1.0 | 2026-12-21 | initial | 首次生成：目录列表/刷新/探测/精选 4 管理接口 + 客户端 /v1/models 精选回退契约；错误码新增 model_not_found/upstream_keys_empty/selection_invalid_model（全局唯一）；枚举 probe_status 定稿引用 |

**变更类型词汇表**：initial/structural/table_added/table_changed/field_added/field_changed/field_removed/enum_added/enum_value_added/enum_value_changed/interface_added/interface_changed/interface_removed/state_added/state_changed/flow_added/flow_changed/rule_added/rule_changed/event_added/event_changed（编号规则：主版本=结构级变更，次版本=接口/字段级增改）。

## 7. 前端调用契约（react-vite-web，页面所需）

### 7.1 页面与路由
- 新增页面 `web/src/pages/Models.tsx`（模型目录，风格沿用管理台：NVIDIA 中继运维控制台视觉，Space Grotesk/Inter/JetBrains Mono，绿 #76b900）
- 路由 `/models`，路由表集中声明（App.tsx），侧边栏新增「模型目录」入口
- 页面私有子组件留在页面目录；列表用现有表格/卡片组件风格

### 7.2 API 客户端（web/src/api/actions.ts 追加，URL 与本文档一一对应）
```ts
// types.ts 追加（snake_case 对齐 VO/AO）
export interface ModelTelemetry { requests: number; errors: number; last_status: number | null; last_seen_at: string | null; }
export interface CatalogModel {
  id: string; model: string; owned_by: string | null; upstream_created: number | null;
  selected: boolean; probe_status: "unprobed" | "available" | "unavailable" | "probe_error";
  probe_latency_ms: number | null; probed_at: string | null;
  probe_key_id: string | null; probe_key_label: string | null; probe_note: string | null;
  first_seen_at: string; last_seen_at: string; created_at: string; updated_at: string;
  telemetry: ModelTelemetry;
}
export interface CatalogRefreshResult { total: number; added: number; marked_missing: number; refreshed_at: string; upstream_key_id: string; }
export interface ProbeResult { id: string; model: string; probe_status: "unprobed" | "available" | "unavailable" | "probe_error"; probe_latency_ms: number | null; probed_at: string | null; probe_key_id: string | null; probe_note: string | null; }

// actions.ts 追加
export const listModels = (params?: { probe_status?: string; selected?: boolean; keyword?: string }) =>
  apiFetch<CatalogModel[]>(withQuery(`${BASE}/models`, params));
export const refreshCatalog = (upstream_key_id?: string) =>
  apiFetch<CatalogRefreshResult>(`${BASE}/models/refresh`, { method: "POST", body: JSON.stringify(upstream_key_id ? { upstream_key_id } : {}) });
export const probeModel = (id: string, upstream_key_id?: string) =>
  apiFetch<ProbeResult>(`${BASE}/models/${id}/probe`, { method: "POST", body: JSON.stringify(upstream_key_id ? { upstream_key_id } : {}) });
export const saveSelection = (ids: string[]) =>
  apiFetch<{ selected_count: number; updated_at: string }>(`${BASE}/models/selection`, { method: "PUT", body: JSON.stringify({ ids }) });
```
（`withQuery` 若 client.ts 无现成实现则新增；`BASE = "/api/v1/admin"` 沿用。探测/刷新的密钥下拉数据复用现有 `listUpstreamKeys()`。）

### 7.3 Hook 三态与错误处理
| Hook/动作 | 触发 | 调用 | 处理 |
|-----------|------|------|------|
| useModels() | 页面加载/筛选变化 | listModels | loading/error/data 三态；error 显示重试 |
| 刷新目录按钮 | 手动点击 | refreshCatalog | 成功提示 total/added/marked_missing；409 upstream_keys_empty → 提示「无启用的上游密钥」并引导至密钥页；503 upstream_unavailable → 提示上游不可达可重试 |
| 行内探测按钮 | 手动点击 | probeModel | 请求中行级 loading；200 一律按返回 probe_status 更新行（probe_error 显示 probe_note）；404 model_not_found → 刷新列表（条目已失效） |
| 勾选+保存 | 复选变更后点击保存 | saveSelection | 成功提示 selected_count；422 selection_invalid_model → 提示含失效条目需刷新目录；失败不更新本地勾选 |
| 探测/刷新密钥选择 | 下拉 | listUpstreamKeys（复用） | 缺省「自动（取一把启用密钥）」 |

### 7.4 客户端行为说明（前端无需实现）
GET /v1/models 为客户端工具（cc-switch 等）调用，管理台前端不消费；精选为空的回退透传由后端完成，页面仅在精选计数处提示「当前为空，客户端将看到全目录」。

## Step 6 全局模板合规性检查（机械自检 M1~M5 + 逐条核查）

| # | 检查项 | 结果 | 证据 |
|---|--------|------|------|
| M1 | 章节结构完整（1.x/3.x/4.x/5.x/6.x 🔒 齐备，2 跨聚合根按需 N/A） | ✅ | 本文档 §1~§7 对照模板 |
| M2 | 接口路径格式（/api/v1/{module}/{resource}[/{id}/{action}]） | ✅ | 4 管理路径合规；/v1/models 为透传域 OpenAI 约定（栈规约 §1 豁免，1.3 注明） |
| M3 | 枚举引用有定义（枚举池无重复） | ✅ | probe_status/auth_mode 均在 04-business-enum.md；probe_status 定稿去标 |
| M4 | 占位符残留（🔒 章节无 TODO/{按需填写}） | ✅ | grep 核对 |
| M5 | 变更记录（6.x changelog 含本次行） | ✅ | §6 v1.0 initial |
| GL | AO/VO 命名与栈规约 §9 对齐；错误码集中且全局唯一；领域对象与 domain-model.md v1.1 一致；接口与 PRD F-1~F-4 一致；前端契约可支撑 D4 PageSpec | ✅ | CatalogQueryAo/CatalogModelVo/…；3.2 唯一性核对（全仓 grep 无占用）；1.4/4.1；4.2 接口清单 ↔ PRD F-1~F-4；§7 |
