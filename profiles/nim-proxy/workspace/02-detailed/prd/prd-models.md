# PRD — models 模型目录与精选

| 属性 | 值 |
|------|-----|
| 模块 | models（模型目录管理 + 客户端模型列表精选/回退） |
| 版本 | v1.0 |
| 日期 | 2026-12-21 |
| 功能类型 | 主数据/台账类（模型目录）+ 透传行为增强（/v1/models） |
| 上游设计 | BA/AA/FL v1.1（00-architecture）：BA 2.2.4 模型目录管理 / 2.1.1.6 模型列表服务；AA S-03（01-03）/ C-01-06 |

## 1. 业务目标（G1）

客户端工具（cc-switch / Codex / Claude Code 等）经 GET /v1/models 获取模型列表，现状透传 NIM 全目录（32 个模型），其中混有已 EOL（如 meta/llama-3.1-8b 返回 410）与 chat 端点不提供（如 google/gemma-3-*-it 返回 404）的模型，客户端会选到不可用模型。本模块为服务所有者提供模型目录治理能力（拉取台账、探测可用性、勾选精选），使客户端可见模型与实际可用模型一致；精选为空时回退透传全目录，保持现状兼容。服务对象：管理员（Owner）治理目录；客户端调用方（ApiClient）获得精选模型列表。

## 2. 功能范围（G2）

**做**：
- 模型目录页：NIM 全目录台账列表（模型 / 探测状态 / 探测延迟 / 遥测可用性），沿用现有管理台视觉
- 刷新目录（手动）：用上游密钥拉取 NIM 目录并与本地台账对齐（新增补入、消失标记，保留既有勾选与探测记录）
- 可用性探测（手动、单模型）：用指定上游密钥对单个模型发一次最小对话请求，记录 可用/不可用+延迟 快照；探测判定区分"模型不可用"与"密钥/限速问题"
- 精选维护：勾选/取消精选模型并保存，全局作用域，精选即时生效
- 客户端 GET /v1/models：精选非空 → 返回精选列表（OpenAI /v1/models 格式）；精选为空 → 回退透传 NIM 全目录（兼容现状）；客户端密钥鉴权沿用现状（auth_mode=enforced/relay_only，枚举池引用）

**不做**（非目标，后续可加）：
- 按客户端 key 分配模型子集（作用域=全局精选列表，用户已确认）
- 模型配额 / 限流 / 模型级路由亲和（未精选模型仍按现状轮换转发，不硬拒）
- 定时自动刷新（仅手动刷新；目录可选缓存 TTL 留 D3 裁决）
- 删除或改动现有 relay/anthropic/responses 翻译行为；模型目录不自动删除（消失模型仅标记）

## 3. 角色定义（G3）

| 角色 | 职责 | 权限 |
|------|------|------|
| 管理员 Owner | 刷新目录、探测模型可用性、维护精选列表 | 管理台模型目录页（ADMIN_TOKEN/会话鉴权沿用） |
| 客户端调用方 ApiClient | 调用 GET /v1/models 获取精选/全目录列表 | 仅模型列表端点（客户端密钥鉴权沿用现状），无管理权限 |

## 4. 功能规格（输入 / 处理 / 输出 / 异常路径）

### F-1 刷新目录（S-03-01，管理员）

| 项 | 内容 |
|----|------|
| 输入 | 管理员点击「刷新目录」；可选指定一把上游密钥（缺省取一把启用的上游密钥） |
| 处理 | 用该 key 调上游 `GET {upstream}/v1/models`（端点公开无鉴权、各 key 返回相同目录，带 key 仅为统一出站通道）；按 ACL 将响应条目（id/owned_by/created）翻译为目录条目；以 model 为幂等键 upsert 对齐台账：新模型补入（first_seen_at）、已有模型更新 last_seen_at、本次未出现模型标记消失；**保留既有 selected 与探测快照不动** |
| 输出 | 刷新结果：目录总数 / 新增数 / 消失标记数；列表刷新为最新台账 |
| 异常 | 上游超时/非 2xx → 不改台账，返回错误（沿用现有错误结构）；密钥池为空 → 提示无可用密钥；响应格式非法（缺 id）→ 丢弃非法条目并计入告警，合法条目照常对齐 |

### F-2 可用性探测（S-03-02，管理员）

| 项 | 内容 |
|----|------|
| 输入 | 模型标识 + 可选指定上游密钥（缺省取一把启用的上游密钥） |
| 处理 | 用指定 key 向 `{upstream}/v1/chat/completions` 发一次**最小对话请求**（极小 max_tokens，控制配额消耗）并计时；按响应判定：2xx → available（记录延迟）；410/404 → unavailable（模型 EOL/端点不提供）；401/403/429/超时/网络错 → probe_error（密钥或限速问题，**不覆盖**既有探测快照）；写入 ProbeSnapshot（probe_status/probe_latency_ms/probed_at/probe_key_id） |
| 输出 | 该模型最新探测快照（状态 + 延迟 + 探测时间 + 所用密钥）；目录列表同步显示 |
| 异常 | 模型不存在于台账 → 校验错误；密钥池为空 → 提示无可用密钥；探测请求失败计入 probe_error（瞬时快照语义，可重测） |

### F-3 精选维护（S-03-03，管理员）

| 项 | 内容 |
|----|------|
| 输入 | 勾选集合变更（批量保存 selected=true/false 的模型清单） |
| 处理 | 以 model 幂等更新台账 selected 字段；精选即时生效（客户端读取同库精选集合） |
| 输出 | 保存后的精选总数；页面刷新 |
| 异常 | 请求含未知模型标识 → 校验错误，整批拒绝（不部分保存）；并发行（单实例单 worker 写）按最后写入生效 |

### F-4 客户端模型列表（C-01-06，客户端调用方）

| 项 | 内容 |
|----|------|
| 输入 | `GET /v1/models` + Bearer 客户端密钥（enforced 时校验，relay_only 时原样转发，沿用现状） |
| 处理 | 读精选集合：**非空** → 按精选条目构造 OpenAI `/v1/models` 响应（`object="list"`，`data[]` 含 id/object="model"/created/owned_by，元数据取自台账）；**为空** → 回退透传上游全目录（复用 C-01-03/C-01-04 现有透传链，兼容现状）；不硬拒未精选模型的对话请求（仍走现有轮换转发） |
| 输出 | OpenAI 兼容模型列表 JSON（精选或全目录） |
| 异常 | 精选读取仓储异常 → 回退透传全目录（fail-open 保可用，待复核默认）；鉴权失败 → 401 沿用现状 |

## 5. 领域对象与关系（G4/G5）

- ModelCatalogEntry（模型目录条目，聚合根/台账）：models 域入口，被 Relay 域读取精选集合
- ProbeSnapshot（探测快照，值对象）：内嵌于 ModelCatalogEntry，不可变替换
- UpstreamKey / RequestLog：Admin 域聚合根，models 域以 ID 引用（详见 domain-model.md v1.1「Models 域」节，本 PRD 不展开）

关系：管理员经管理台写 ModelCatalogEntry（刷新对齐/探测/勾选）；Relay 域 C-01-06 读 selected 集合构造精选响应；探测以 probe_key_id 引用 UpstreamKey；遥测可用性为 RequestLog 聚合的派生展示值。

## 6. 业务字段（T1）

| 对象 | 关键字段 |
|------|---------|
| ModelCatalogEntry | id, model(唯一), owned_by, selected, first_seen_at, last_seen_at, created_at, updated_at + ProbeSnapshot 内嵌字段 |
| ProbeSnapshot（值对象） | probe_status, probe_latency_ms, probed_at, probe_key_id |

具体列与约束（唯一键/索引）由 D3 细化（D1 建表走 wrangler migrations，np_model_catalog，前缀沿用 np_）。

## 7. 状态流转（T2）

- ModelCatalogEntry.probe_status：`unprobed → available/unavailable/probe_error`（首次探测）；`available/unavailable → 任意状态`（重测覆盖）；`probe_error → available/unavailable`（换 key 重测）。枚举引用枚举池 probe_status（unprobed/available/unavailable/probe_error）。
- ModelCatalogEntry.selected：布尔开关（与密钥 enabled 同型，非状态机），手动勾选，无自动变更。
- 无删除终态：消失模型保留台账仅标记（EOL 模型不自动删除）。
- 无审批流（T3 不适用）。

## 8. 查询筛选（T4）

- 模型目录列表：按探测状态（probe_status）、精选状态（selected）、模型名关键字筛选；目录量千级以下，分页可选（D3 定）。
- 遥测可用性展示：按模型读 np_request_log 聚合（最近成功/失败），派生展示值（P2），不持久化。

## 9. 被引用关系（T1a）

ModelCatalogEntry 被 Relay 核心域（C-01-06）引用 → 需提供「精选模型集合读取」服务接口（内部仓储读取，非对外 CRUD）；Admin 域 UpstreamKey 被 models 以 ID 引用（探测/拉取用钥）。

## 10. 集成（T6/T7/T8）

- T6 对接系统：上游 NVIDIA NIM（目录 `GET /v1/models` 公开端点 + chat `POST /v1/chat/completions` 探测）；存储 SQLite/D1（共用迁移 SQL，wrangler migrations 落地，D1 .exec 多行 DDL 已知不可用）；前端 React SPA 沿用管理台（NVIDIA 中继运维控制台视觉，Space Grotesk/Inter/JetBrains Mono，绿 #76b900）。
- T7 数据映射（ACL）：NIM 目录响应 `data[]` 条目 → 本地条目（`id→model`、`owned_by→owned_by`、`created→created 元数据`）；非法条目（缺 id）丢弃。精选响应按 OpenAI 格式反向构造。
- T8 幂等：刷新以 model 幂等 upsert（重复刷新不产生重复条目、不丢勾选）；探测为覆盖写快照（重测幂等）；精选保存为集合覆盖式更新。

## 11. 非功能（N1-N4）

- N1 性能/量级：目录 ~32 条（千级以下）；/v1/models 精选为单读查询，延迟增量可忽略；刷新/探测均手动触发，探测每模型一次最小请求，控制在账户级限速（约 40 RPM）之内。
- N2 异常：刷新失败不动台账；probe_error 不覆盖既有快照；精选读取失败 fail-open 回退透传（待复核默认）；管理接口鉴权未配置时禁用（沿用）；双部署（Workers=D1 中央库 / 服务器=本地 SQLite）不共享状态（ADR-008），精选与目录需在各实例分别维护（见待复核）。
- N3 规则：精选全局作用域不分客户端 key；精选为空回退透传（兼容现状）；探测最小化请求省配额；探测为瞬时快照随上游变化需重测；刷新保留既有精选与探测记录。
- N4 历史：ProbeSnapshot 携带 probed_at/probe_key_id 可追溯；first_seen_at/last_seen_at 提供目录演进追溯；无操作日志额外要求（管理台操作沿用现有日志惯例）。

## 12. 待复核（无人值守默认裁决）

| # | 裁决 | 说明 |
|---|------|------|
| 1 | 精选读取失败 fail-open 回退透传 | 保证客户端可用性优先；若希望 fail-closed（500）需复核 |
| 2 | 双实例精选各自维护 | ADR-008 两实例不共享状态；生产（Workers+D1）单一事实源，服务器备份实例需各自勾选或从 D1 导出（运维约定，D5/B 阶段细化） |
| 3 | probe_error 语义 | 401/403/429/超时视为"探测未决"不覆盖快照；若希望一律记 unavailable 需复核 |
| 4 | 目录缓存 TTL | 仅手动刷新；可选缓存 TTL 交 D3 裁决（用户已确认延后） |

## PRD 完备性检查 — 通过

功能类型：主数据/台账类 + 透传行为增强
检查项：G1-G5 ✅ / T1, T1a, T2, T4, T6, T7, T8 ✅ / N1-N4 ✅（T3 审批、T5 导出、T9 工具输入输出规格不适用）
可进入 D3 API 设计。
