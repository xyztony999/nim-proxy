# 领域模型 — NIM Proxy

| 属性 | 值 |
|------|-----|
| 版本 | v1.1 |
| 日期 | 2026-12-21 |
| 范围判定 | PRD 标注模块（admin/relay/models）→ 范围明确，跳过战略设计 Step 1-3（Models 域分层见 B1-B4 佐证） |

## 本域信息

| 项目 | 内容 |
|------|------|
| 本域名称 | Admin（密钥治理 + 用量观测，支撑域）；Relay（中转，核心域）；Models（模型目录治理，支撑域，v1.1 新增） |
| 领域分层 | Relay=核心域；Admin=支撑域；Models=支撑域；运行时适配/遥测=通用域（平台） |
| 聚合根 | UpstreamKey、ClientKey、RequestLog、UsageAggregate；ModelCatalogEntry（Models） |

## Models 域战略设计佐证（B1-B4，v1.1）

B1 术语：「模型」在 Relay=请求统计维度，在 Models=目录台账聚合根 → 独立；B2 流程：拉取/探测/精选为独立管理台流程 → 独立；B3 规则：精选回退/探测判定自成体系 → 独立；B4 引用：被 Relay（C-01-06 读精选）引用 → 独立。3+ → 独立业务域 Models，分层判定：无状态机主链、含业务规则（精选作用域/探测判定/回退兼容）、被核心域编排调用 → 支撑域。

## 业务域清单

| 上下文名 | 领域分层 | 聚合根 | 核心职责 | 关联上下文 |
|---------|---------|--------|---------|-----------|
| Relay | 核心域 | （RelayRequest 为过程数据，无持久聚合根） | 鉴权/选钥/透传/回传/重试 | Admin（读密钥、写遥测）、Models（读精选） |
| Admin | 支撑域 | UpstreamKey, ClientKey, RequestLog, UsageAggregate | 密钥治理 + 用量观测 | Relay（被引用）、Models（用钥/读遥测） |
| Models | 支撑域 | ModelCatalogEntry | 目录拉取对齐 / 可用性探测 / 精选维护 | Relay（被读精选）、Admin（用钥/读遥测） |
| Platform | 通用域 | — | 健康/运行时适配/遥测采集 | 全部 |

## 领域对象清单

| 对象名 | 分类 | 与上级关系 | 核心业务字段 | 关键枚举字段 | 备注 |
|--------|------|-----------|------------|------------|------|
| UpstreamKey | 聚合根 | Admin 域入口 | id,label,secret,enabled,created_at,last_used_at | enabled(bool) | A2/A3/A4 通过；被 Relay 引用 |
| KeyHealth | 值对象 | UpstreamKey 内嵌 | last_error_status,consecutive_failures | — | 不可变，替换 |
| ClientKey | 聚合根 | Admin 域入口 | id,name,secret,enabled,created_at,last_used_at,revoked_at | enabled(bool) | 撤销=软删除终态 |
| RequestLog | 聚合根（台账） | Admin 域入口 | id,ts,client_key_id,upstream_key_id,method,path,model,status,latency_ms,stream,prompt_tokens,completion_tokens | stream(bool) | 只读追加；ID 引用密钥 |
| UsageAggregate | 聚合根（台账） | Admin 域入口 | bucket,bucket_type,dimension_type,dimension_value,requests,errors,rate_limited,prompt_tokens,completion_tokens | bucket_type,dimension_type | 由 RequestLog 聚合 |
| RelayConfig | 值对象/过程数据 | 只读展示 | upstream,connect_timeout,read_timeout,auth_mode | auth_mode | env 来源，P2 |
| RelayRequest | 过程数据 | 不持久化 | method,path,body,headers | — |  transient，遥测落 RequestLog |
| ModelCatalogEntry | 聚合根（台账） | Models 域入口 | id,model(唯一),owned_by,selected,first_seen_at,last_seen_at,created_at,updated_at | probe_status | A1-A4 通过：快照组原子写、被 Relay 读精选、探测/勾选唯一入口、selected 驱动客户端可见集合；消失模型仅标记不删除 |
| ProbeSnapshot | 值对象 | ModelCatalogEntry 内嵌 | probe_status,probe_latency_ms,probed_at,probe_key_id | probe_status | 不可变替换（同 KeyHealth 先例）；probe_key_id 关联 Admin.UpstreamKey |

## 子流程 I/O 契约

无（本系统无审批/多轮子流程）。

## 关联领域对象（边界说明）

| 关联领域对象 | 所属业务域 | 关联字段 | 需获取信息 | 触发关系 | 映射模式 |
|------------|--------|---------|----------|---------|---------|
| ClientKey | Admin | RequestLog.client_key_id | 名称（展示） | 请求完成写日志 | 同域 ID 引用 |
| UpstreamKey | Admin | RequestLog.upstream_key_id | 标签（展示） | 请求完成写日志 | 同域 ID 引用 |
| UpstreamKey/ClientKey | Admin | Relay 读取启用密钥 | secret/enabled | 每次中转 | ACL（Relay 经仓储接口读，不持有 Admin 模型） |
| UpstreamKey | Admin | ProbeSnapshot.probe_key_id、刷新/探测选钥 | secret、标签（展示） | 刷新目录 / 探测时取用 | ACL（Models 经仓储接口读，不持有 Admin 模型） |
| RequestLog | Admin | 遥测可用性派生（按 model 聚合最近成功/失败） | model/status/latency | 目录页展示 | ACL（只读聚合，不持久化到 Models） |
| ModelCatalogEntry | Models | Relay 读取 selected 精选集合 | model/owned_by/created | 客户端 GET /v1/models | OHS + ACL（Relay 经仓储接口读精选，不持有 Models 模型） |

## 过程数据分类表

| 数据项 | 类别 | 处理方式 |
|--------|------|---------|
| 查询筛选/分页参数 | P1 | 接口入参，不持久化 |
| 密钥脱敏展示值/状态名称 | P2 | 前端派生 |
| operList/按钮可见性 | P2 | 状态+权限计算 |
| 分页包装/下拉选项 | P4 | 传输载体 |
| RelayRequest 请求体 | P7 | 透传，不持久化（只读检视 model/usage） |
| 目录筛选条件（探测状态/精选/关键字） | P1 | 接口入参，不持久化 |
| 遥测可用性派生值 | P2 | 按 model 读 RequestLog 聚合展示，不持久化 |
| 精选响应 JSON（object=list, data[]） | P4 | OpenAI 格式传输载体，按台账构造 |
| 刷新对齐结果（新增/消失计数） | P7 | 一次性计算结果 |
| 探测请求体（最小 chat 请求） | P7 | transient，结果落 ProbeSnapshot |

## 跨域集成

- Relay → Admin：ACL + OHS（经仓储接口读启用密钥；写 RequestLog）
- Admin → 前端：OHS（REST /api/v1/admin/*）
- Relay → NIM：ACL（透传防腐，OpenAI 兼容协议=遵奉者）
- Relay → Models：ACL + OHS（C-01-06 经仓储接口读精选集合；精选为空回退透传不经 Models）
- Models → Admin：关联领域对象 ID 引用（probe_key_id→UpstreamKey；遥测可用性只读聚合 RequestLog）
- Models → NIM：ACL（目录响应翻译为本地条目）+ 遵奉者（探测请求走 OpenAI 兼容协议）
- 存储：Platform 仓储适配（SQLite/D1 共用迁移 SQL）

## 库表映射（D3 DDL 输入，表前缀 np_）

| 聚合根 | 表 | 主键 | 标准字段 |
|--------|-----|------|---------|
| UpstreamKey | np_upstream_key | id TEXT(32) | created_at, updated_at |
| ClientKey | np_client_key | id TEXT(32) | created_at, updated_at, revoked_at(软删除) |
| RequestLog | np_request_log | id TEXT(32) | ts（追加，无更新） |
| UsageAggregate | np_usage_aggregate | id TEXT(32) | bucket+dimension 唯一约束 |
| ModelCatalogEntry | np_model_catalog | id TEXT(32) | created_at, updated_at；model 唯一约束；迁移走 wrangler migrations（D1 .exec 多行 DDL 不可用），列细化 D3 |

## 更新记录

| 版本 | 日期 | 更新说明 |
|------|------|---------|
| v1.0 | 2026-11-23 | 初始生成（admin/relay 域） |
| v1.1 | 2026-12-21 | models 模块 D2：新增 Models 支撑域（B1-B4 佐证）、聚合根 ModelCatalogEntry、值对象 ProbeSnapshot；补关联领域对象（UpstreamKey/RequestLog/ModelCatalogEntry）、过程数据、跨域集成与 np_model_catalog 库表映射 |
