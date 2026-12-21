<!-- kb-generated: 2026-11-23 | sources: 5 | assumptions: 2 | open: 1 -->

# 业务概念知识库

> 来源与假设见 [source-index.md](../source-index.md)。对象英文名属假设（A1 / A2）的，用于接口与模型命名前先确认。

## 业务对象

| 对象 | 英文 | 定义 | 关键字段 |
|------|------|------|---------|
| 上游密钥 | UpstreamKey ⚠️假设（A2） | 调用 NVIDIA NIM 用的真实密钥（`nvapi-` 前缀），只存在服务器上；多把组成密钥池轮询使用 | 密钥值、在池中的顺序 |
| 客户端密钥 | ProxyKey ⚠️假设（A1） | 客户端访问本代理时出示的自定义密钥（`Authorization: Bearer`），与上游密钥解耦 | 密钥值 |
| 中转请求 | RelayRequest | 客户端经代理发往上游的一次调用（`/v1/*` 透传） | 方法、路径、查询串、请求体、响应状态码、流式/非流式 |
| 上游 | Upstream | 被代理的 OpenAI 兼容服务，默认 NVIDIA NIM | 地址（`NIM_UPSTREAM`） |
| 服务实例 | ProxyInstance | 一台服务器上的一个部署单元（systemd 服务） | 端口、上游地址、上游密钥数量、鉴权开关 |

## 角色

| 角色 | 英文 | 职责 | 操作对象 |
|------|------|------|---------|
| 服务所有者 | Owner ⚠️假设（A3：仅此一个管理角色） | 部署服务、配置上游密钥与客户端密钥、看日志排障 | 上游密钥、客户端密钥、服务实例 |
| 客户端调用方 | ApiClient | 用客户端密钥调用 `/v1/*`（LobeChat / NextChat / OpenAI SDK / 自写脚本） | 中转请求 |
| 上游服务 | Upstream | 接收转发的请求并返回结果 | — |

## 业务流程：一次中转请求

1. **客户端鉴权**：`PROXY_API_KEYS` 非空时校验 Bearer 令牌，不通过返回 401；为空时是纯透传模式，客户端自己的 Authorization 原样转发上游
2. **选上游密钥**：从密钥池按轮询取一把（进程内循环游标）
3. **转发**：方法、路径、查询串、请求体原样透传；剔除逐跳头；有上游密钥时替换 Authorization
4. **失败换密钥**：上游返回 401/403/429 且还有未尝试的密钥时，关闭当前响应、换下一把重试（每把最多试一次）
5. **回传**：响应是 `text/event-stream` 则流式透传并禁止代理层缓冲；否则整体缓冲后按原状态码、原响应头、原响应体返回

## 状态机

| 对象 | 状态 | 流转 | 触发 |
|------|------|------|------|
| UpstreamKey（管理台引入后） | enabled / disabled | enabled ↔ disabled | 管理员手动启停（ADR-013，不自动停用） |
| ClientKey（管理台引入后） | enabled / disabled / revoked | enabled ↔ disabled；enabled/disabled → revoked（终态） | 管理员手动启停 / 撤销（软删除） |
| RequestLog / UsageAggregate | 无状态 | 追加写 + 过期清理 | 请求完成 / 聚合周期 |
| ModelCatalogEntry.probe_status | unprobed / available / unavailable / probe_error | unprobed → 任意（首次探测）；available/unavailable → 任意（重测覆盖）；probe_error → available/unavailable（换 key 重测） | 手动探测覆盖写（枚举池 probe_status） |
| ModelCatalogEntry.selected | 布尔开关 | 勾选/取消，手动，无自动变更 | 精选即时生效（非状态机） |

> 现状（管理台引入前）：所有配置来自环境变量，重启生效；密钥无生命周期。

## 管理台新增实体（Admin 域，D0 确认）

| 对象 | 英文 | 定义 | 关键字段 |
|------|------|------|---------|
| 请求日志 | RequestLog | 一次中转请求的遥测记录（只读检视，不改字节，ADR-012） | ts、client_key_id、upstream_key_id、method、path、model、status、latency_ms、stream、prompt_tokens、completion_tokens |
| 用量聚合 | UsageAggregate | 按小时/天 × 维度（密钥/模型/状态）的聚合 | bucket、维度、requests、errors、tokens |
| 运行配置 | RelayConfig | 只读展示的运行参数（env 来源） | upstream、timeouts、auth_mode |

## 模型目录实体（Models 域，D0(models)/D2 确认，2026-12-21）

| 对象 | 英文 | 定义 | 关键字段 |
|------|------|------|---------|
| 模型目录条目 | ModelCatalogEntry | NIM 目录的本地台账条目（Models 支撑域聚合根）；消失模型仅标记不删除 | model（唯一）、owned_by、selected（精选）、first_seen_at、last_seen_at |
| 探测快照 | ProbeSnapshot | 值对象，内嵌于目录条目；用上游密钥对单模型发最小对话请求的瞬时结果，替换不修改 | probe_status、probe_latency_ms、probed_at、probe_key_id |
| 精选集合 | CuratedModelList | 被勾选（selected）条目的派生集合，全局作用域，决定客户端 /v1/models 可见模型；精选为空回退透传全目录 | （派生，不单独持久化） |

## 业务规则

| 编号 | 规则 | 来源 |
|------|------|------|
| R-01 | 请求体与响应体不解析、原样透传；NIM 升级参数无需改代码 | README.md |
| R-02 | NVIDIA 限速是账户级（免费账户约 40 RPM）；同一账户多密钥共享额度，轮换不提升吞吐，只在多账户密钥之间有效（多账户有封号风险） | README.md |
| R-03 | 仅 401 / 403 / 429 触发换密钥重试；其他错误直接回传 | app.py |
| R-04 | CORS 全开放（来源 / 方法 / 请求头均为 `*`），供浏览器端客户端调用 | app.py |
| R-05 | 交互式文档端点（`/docs`、`/redoc`）关闭 | app.py |
| R-06 | 连接超时默认 15 秒，读超时默认 600 秒（大 `max_tokens` 的流式回复可能持续数分钟） | app.py、.env.example |
| R-07 | 单 worker 运行；密钥轮询游标是进程内状态，重启归零 | app.py、deploy.sh |
| R-08 | 客户端密钥留空等于不鉴权，公网部署不推荐 | .env.example |
| R-09 | 已有 `.env` 在重新部署时保留；`.env` 权限 600 | deploy.sh |
| R-10 | 反代层必须关闭缓冲（`proxy_buffering off`），否则流式输出卡顿或一次性吐出；请求体上限 64m（base64 图片） | nginx-nim-proxy.conf、README.md |
| R-11 | 探测判定：2xx→available；410/404→unavailable（EOL/端点不提供）；401/403/429/超时→probe_error（密钥或限速问题，不覆盖既有快照）；探测为最小请求省配额 | D0(models)/D2 决策（prd-models.md F-2） |
| R-12 | 客户端 /v1/models：精选非空返回精选列表（OpenAI 格式）；精选为空回退透传全目录；未精选模型不做硬拒，仍按现状轮换转发；精选全局作用域不分客户端 key | D0(models) 用户决策 |
