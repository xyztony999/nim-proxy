# Gate 1 验证报告 — 设计→代码门控

| 属性 | 值 |
|------|-----|
| 模块 | models（模型目录与精选） |
| 检查时间 | 2026-12-21 |
| API 文档版本 | models-api.md v1.0（2026-12-21） |
| 检查范围 | D1（00-architecture BA/AA/FL v1.1 + CHANGELOG）/ D2（prd-models.md + domain-model.md v1.1）/ D3（models-api.md）/ D4（interaction/owner/models/models.md） |
| 激活链 | python-fastapi（backend）→ react-vite-web（frontend）→ nim-proxy（业务） |
| 判定 | **WARN**（0 项阻断；4 项非阻塞建议，见「建议项」） |

> 编号口径：产物质量检查唯一编号源为 engine-rules.md G1-01~G1-11；执行展开按 validation skill Gate 1（PRD 就绪 G/T/N、API 文档完整性 CH/GL、前后端契约 CT）；设计侧阶段汇总预检 S1~S8 按 design skill。Java 业务栈清单条目（统一 POST、Result\<T\>、{module}_id、MQ、审批、标签池、operList 等）按「异栈激活以该栈规则替换」处理，替换依据 python-fastapi `backend-02-api-conventions.md` §10 映射表，逐项标 N/A 并注明，不计 FAIL。

## 一、PRD 就绪检查（prd-models.md v1.0）

| 层级 | 通过/总数 | 状态 | 证据 |
|------|----------|------|------|
| 第一层（G1-G5） | 5/5 | PASS | G1 目标 §1（EOL/404 模型混入目录、为谁解决）；G2 做/不做 §2；G3 角色 §3（Owner/ApiClient+权限）；G4 对象 §5；G5 关系 §5（写入口/读精选/ID 引用） |
| 第二层（T 系列适用项） | 7/7 | PASS | T1 字段 §6；T1a 被引用 §9；T2 状态流转 §7；T4 筛选 §8；T6 对接 §10；T7 映射 §10（id→model、owned_by、created）；T8 幂等 §10（model upsert/快照覆盖/集合覆盖）；T3 审批、T5 导出、T9 工具声明不适用（§完备性检查行；T3 由 §7「无审批流」佐证） |
| 第三层（N1-N4） | 4/4 | INFO | §11：N1 量级/限速；N2 异常（fail-open 待复核 1、双实例待复核 2）；N3 规则；N4 溯源（probed_at/probe_key_id、first/last_seen_at） |

T5「导出不适用」未附一句理由，但 D3/D4 全链无导出接口/按钮，链内一致，不阻塞（见建议项 W-2 附注）。

## 二、API 文档完整性（models-api.md，按 python-fastapi 栈规约映射核查）

| 章节 | 通过/总数 | 状态 | 说明与证据 |
|------|----------|------|-----------|
| 第1章 模块设计概述 | 11 过 +1 N/A /12 | PASS | CH1-001~004/006/008~012 过（§1.1~1.5）；CH1-005 混合模式 N/A（栈无该机制，§1.4 以功能类型标注替代）；CH1-007 子流程：无子流程，D2 domain-model.md「子流程 I/O 契约：无」已声明，语义一致；CH1-011 说明列含「仓储/HttpClient」字样，为 ACL/OHS 映射模式必要说明，可接受 |
| 第2章 跨聚合根设计 | N/A | N/A | 单聚合根 ModelCatalogEntry，§2 注明，对 UpstreamKey/RequestLog 仅 ID 引用 |
| 第3章 应用/基础设施层 | 15 过 +1 N/A /16 | PASS | CH3-001/004 路径合规；CH3-002/003 栈替换（REST+真实状态码+直返，§1.3 依栈规约 §10）；CH3-005 operList N/A（无状态驱动按钮）；CH3-006~016 过（require_admin §3.1、角色 §3.3、数据权限 §3.3、枚举+来源池 §3.4、错误码含 401 §3.2、配置项 §3.4） |
| 第4章 聚合根详细设计（ModelCatalogEntry，含 005/016 子项共 87 条） | 44 过 +43 N/A /87 | PASS | 0 未过。N/A 均为 Java 模板条目（code/number 编码层、部门/合作方等冗余成组、标签池、审批/驳回、子流程、三层接口、workflow-callback、operList、options、事务/MQ/领域事件模板）或本模块不适用项，替换依据栈规约 §10；通过项：表结构/字段 §4.1、审计字段省略已注明 §4.1（栈规约 §10 允许）、乐观锁按需未选（单写者）、无删除设计替代软删除（消失仅标记）、枚举池核对 §3.4、冗余完整性（probe_key_label/telemetry 派生不落库）§4.1、不变量 §4.1、状态/流转 §4.1、接口清单+权限 §4.2、服务方法规格 §4.2、校验规则 §4.2 各接口、错误码 snake_case（栈映射）、仓储契约 8 方法 §4.2、关联域调用 §1.5/§4.2 |
| 第5章 模块清单汇总 | 12 过 +11 N/A /23 | PASS | 对外服务清单 §5.1（含内部 OHS curated_models）；DDL §5.2 基于 §4.1 字段一致；主键 TEXT(32) 禁自增合规；索引 2 个 ≤5、无 VARCHAR>255 索引；N/A 项：options/detail 服务（本模块无详情设计，D4 §5.2 声明）、utf8mb4/InnoDB（SQLite/D1）、金额/数量 DDL 类型（无此类字段）、_ext/_tag/_attach/_log/_approval 附属表（无） |
| 全局一致性 GL | 15 过 +7 N/A /22 | PASS | GL-001a 头日期=更新记录日期=2026-12-21；GL-002 选填章节注明跳过原因（§2 N/A、分页豁免 §3.4）；GL-004/006/007/009/012/021/022/026/027/028 过；GL-003/005/008/029/030/031/032 N/A（无混合模式/子流程/事件/子表 withXxx/options/dict-batch，栈映射） |

机械自检复核（本门控实跑，非转抄文档自评）：
- M1 结构：§1~§7 与 d3 模板对照齐备（§7 前端调用契约为栈附加章，M1 只要求 🔒 章节存在，不禁止附加章）。
- M2 路径：`grep -o -E -e '/api/v1/admin/models[^ |)`]*' 02-detailed/api/models-api.md` 实跑输出 4 条管理路径（models、models/refresh、models/{id}/probe、models/selection）+ 透传域 GET /v1/models（grep -n 实证 13 处）；/v1/models 豁免已在 §1.3 注明理由（栈规约 §1 透传豁免）。
- M3 枚举：probe_status/auth_mode 均在 04-business-enum.md（23-26 行、9-10 行）有定义且标正式，池内无重复。
- M4 占位符：`grep -rn -E "TODO|TBD|FIXME|按需填写|待填写|待补充|占位|placeholder|XXX|\{按需" <五份产物>` 实跑唯一命中为 models-api.md:280 自检表描述行本身，无真实占位符。
- M5 变更记录：§6 v1.0 initial 行 + 变更类型词汇表齐备。

## 三、前后端契约一致性（CT 系列）

| 编号 | 检查项 | 状态 | 证据 |
|------|--------|------|------|
| CT-001 | API 路径与 PageSpec Action 对齐 | PASS | D3 §4.2 接口清单 ↔ D4 §4 Action 表实跑比对：GET models / POST refresh / POST {id}/probe / PUT selection 逐条一致（grep 输出见上）；/v1/models 由客户端消费，D4 §6 声明前端不调用 |
| CT-002 | 请求/响应字段与页面字段对应 | PASS | 列表列（model/selected/probe_status/probe_latency_ms/probed_at/probe_key_label/telemetry.*/last_seen_at）与查询条件（probe_status/selected/keyword）均在 CatalogModelVo/CatalogQueryAo 字段集内（D3 §4.2）；`grep -o` 实跑字段名计数确认 D4 引用无臆造；「消失角标」的刷新时间基准存在跨会话缺口 → 非阻塞建议 W-4 |
| CT-003 | 枚举值前后端一致 | PASS | probe_status 4 值（unprobed/available/unavailable/probe_error）与 label 在枚举池（04-business-enum.md:23-26）、D3 §3.4/§7.2 TS 类型、D4 §3 三方一致 |
| CT-004 | Action 表所有 Action 有对应接口 | PASS | 5 Action：4 个对应 D3 §4.2；listUpstreamKeys（复用）对应 api-admin.md:104 `GET /api/v1/admin/upstream-keys`，且 web/src/api/actions.ts:37 现存该函数，复用声明成立 |
| CT-005 | 列表列字段来源于 ListVO | PASS | D4 §5.1 字段来源行声明 + 逐字段核对全在 CatalogModelVo |
| CT-006 | 表单页字段来源于 SaveAO | PASS（N/A） | 无独立表单页（D4 §5.2 注明）；精选集合经 SelectionSaveAo.ids 全量提交，字段存在 |
| CT-007 | 字典 Key 与后端枚举对应 | PASS | probe_status 声明定义于 app/schemas/catalog.py（StrEnum，D3 §3.4），D4 §3 按 enum_pool 引用，无自造字典 |
| CT-008 | 分步表单 generate-id/save-* | N/A | 无分步表单 |

错误码全局唯一性（CT 补充核对，实跑）：`grep -rn "model_not_found\|upstream_keys_empty\|selection_invalid_model" --include="*.md"` 全仓仅出现于 models-api.md（定义）与 PageSpec（消费），无重复占用；沿用码 unauthorized/not_found/validation_error/internal_error/upstream_unavailable 均已在 api-admin.md §3.2 定义（grep 实证）。

## 四、产物质量检查汇总（engine-rules G1-01~G1-11）

| # | 检查项 | 结果 | 证据 |
|---|--------|------|------|
| G1-01 | 架构文档与模块设计一致 | ✅ | BA 2.1.1.6 模型列表服务 + 2.2.4 模型目录管理（business-arch.md:74-76,130-144）↔ AA C-01-06 + S-03-01~03（application-arch.md:117-128,220-264）↔ FL S-03 菜单组（function-list.md:101-128）↔ PRD F-1~F-4（F-1→S-03-01…F-4→C-01-06）↔ API 4+1 接口归属一致 |
| G1-02 | PRD 覆盖业务场景与角色 | ✅ | 治理三场景+客户端列表/回退全覆盖；Owner/ApiClient 双角色带权限边界（§3）；做/不做边界明确（§2） |
| G1-03 | API 设计完整（路径/请求/响应/错误码） | ✅ | 每接口有方法/路径/AO/VO JSON 示例/校验与错误码（§4.2）；全局错误码表 §3.2（3 新增全局唯一实跑核对）；GET /v1/models 给出 OpenAI 格式响应示例（§4.2:159-167） |
| G1-04 | 交互覆盖页面类型 | ✅ | config 单页覆盖列表/筛选/工具栏/行动作/空态/加载/错误反馈（models.md §5.1）；表单页/详情页 N/A 有理由且与 D3 接口面一致（§5.2：无 SaveAO 表单、无 GET /{id} 详情接口）；审批 N/A（无审批流） |
| G1-05 | API 字段与交互规格字段对齐 | ✅ | 见 CT-002/005；字段名 grep 实跑比对一致 |
| G1-06 | 状态机定义完整 | ✅ | probe_status 状态定义+流转+触发条件三方一致（PRD §7 → domain-model.md:41-42 → models-api.md §4.1 状态；枚举池 04-business-enum.md:23-26）；selected 声明为布尔开关非状态机；无删除终态声明 |
| G1-07 | 枚举定义统一无冲突 | ✅ | probe_status 本次 D3 定稿去 draft 入池（04-business-enum.md:23-26 正式）；API/D4 引用的枚举均在池有定义、无重复；未引用任何 draft 枚举（03-common-enums.md enable_status 仍 draft 且未被引用） |
| G1-08 | 接口路径符合规范 | ✅ | 管理 4 接口符合 /api/v1/{module}/{resource}[/{id}/{action}]（栈规约 §2；engine /domain/resource/action 三级）；PUT selection 为子资源全量更新（栈 §2/§3）；/v1/models 为透传域 OpenAI 约定，豁免已注明（D3 §1.3 + 栈规约 §1） |
| G1-09 | 设计文档 changelog 已填写 | ✅ | BA/AA/FL 更新记录 v1.1（business-arch.md:206-208 等）+ 00-architecture/CHANGELOG.md:8 联动行；API §6 v1.0；PageSpec §10 v1.0；domain-model.md:94-99 v1.1。PRD 无独立更新记录章节（v1.0 initial，与 prd-admin.md 先例及 d2 分册模板一致，非阻断 → W-2） |
| G1-10 | 状态索引模块状态已更新 | ✅* | INDEX.md modules.models requirement/api/interaction 均 complete 且 note 与产物对齐（INDEX.md:38-40）；顶层 pipeline 条目 models-arch 仍 status: partial/next "D2 PRD" 落后于实际进度，本次门控按 ask 指令同步修正（修正动作见 §七） |
| G1-11 | 跨阶段模型一致性 | ✅ | API 领域对象（ModelCatalogEntry/ProbeSnapshot/关联 UpstreamKey+RequestLog）↔ D2 领域模型 v1.1 对象清单/库表映射 np_model_catalog 一致（domain-model.md:41-42,92）；D3 细化新增列 probe_note/upstream_created 已在 D3 声明来源且 PRD §6 授权细化，D2 字段清单未回补 → 非阻塞 W-1；PageSpec 5 Action ↔ API 5 接口一一对应（S7） |

## 五、设计侧阶段汇总预检（design skill S1~S8）

| # | 预检项 | 结果 | 说明 |
|---|--------|------|------|
| S1 | 三文档全局检查 | ✅ | BA/AA/FL v1.1 树/分层/依赖逐层对得上，变更管理入口=BA 向下级联（CHANGELOG.md:8） |
| S2 | PRD 完备性检查 | ✅ | G1-G5/T 适用项/N1-N4 全过（本报告 §一独立复核，非转抄） |
| S3 | 领域模型分离 | ✅ | 5 类对象齐备：聚合根 ModelCatalogEntry、值对象 ProbeSnapshot、子流程无（声明）、关联领域对象表、过程数据 P1/P2/P4/P7（domain-model.md:30-72）；B1-B4 独立域佐证（domain-model.md:17-19） |
| S4 | API 全局模板合规 | ✅ | M1~M5 复核通过（见 §二机械自检复核）；Java 条目按栈规约 §10 替换，N/A 均注明 |
| S5 | API 变更摘要 | ✅ | models-api.md §6 变更记录表 + 词汇表 + 版本号规则 |
| S6 | PageSpec 输出校验 | ✅ | FX 九节结构核对（§9）+ Action/字段/文案/路由实跑复核；ER-04 文案为人话（§5.1 提示语逐条读过：直白、给下一步，无 emoji/系统腔）；ER-05 无敏感信息 |
| S7 | 跨阶段一致性 | ✅ | 见 G1-11；附 2 项非阻塞建议（W-1/W-4） |
| S8 | 枚举池无冲突 | ✅ | 池内无重复定义；引用均为正式条目；新增值 probe_error 语义在池/D3/D4 三方一致 |

## 六、建议项（WARN，不阻塞）

| # | 问题 | 建议 |
|---|------|------|
| W-1 | D2 domain-model.md 领域对象清单（:41-42）未回补 D3 细化新增列 probe_note / upstream_created（models-api.md:95,101 已声明「D3 细化新增列」） | domain-model 下一版（B 阶段前或随 B 修订）补记两列，保持 D2↔D3 字段清单逐字对齐 |
| W-2 | prd-models.md 无独立「更新记录」章节（仅属性表版本行 v1.0）；T5 导出不适用未附一句理由 | 与 prd-admin.md 先例和 d2 分册模板一致故不阻断；后续 PRD 增量变更时补变更记录行，并给「不适用」项各附一句理由 |
| W-3 | INDEX.md 顶层 pipeline 条目 models-arch 在 D2-D4 完成后仍为 status: partial / next "D2 PRD"（INDEX.md:5），状态索引新鲜度缺口 | 本次门控已按指令修正为 complete；后续每阶段归档同步刷新该条目 |
| W-4 | 「已从上游消失」角标依赖 last_seen_at < 「最近刷新时间」（models.md:75；models-api.md:145），但「最近刷新时间」仅存在于刷新动作响应 CatalogRefreshVo.refreshed_at，列表接口未提供全局 last_refreshed_at，页面刷新/换会话后角标失去比较基准 | B 阶段裁决：列表响应补充服务端 last_refreshed_at 元数据，或行级加派生 missing 布尔，或前端本地持久化最近刷新时间；任选其一，避免前端时钟/时区偏差 |

## 七、门控动作记录

- 报告落 `{ws.reports}/gate1-models-2026-12-21.md`（本文件）。
- 按 ask 指令更新 `{ws.index}`：modules.models.gates.gate1 → warn（0 阻断 + 4 建议项）；顶层 pipeline 条目 models-arch → complete（W-3 修正）。
- 实跑命令清单（Git Bash，均在 D:/Project/nim-proxy 下执行）：占位符 grep（五份产物+枚举池）、路径提取 grep（D3/D4）、错误码全仓 grep、沿用码 grep（api-admin.md）、字段名 grep 计数（D4）、枚举值计数 grep（池/D3/D4）、前端契约核验 grep（web/src/main.tsx:21 basename、web/src/api/actions.ts:16,37 BASE 与 listUpstreamKeys、web/src/App.tsx:29-42 现有 7 路由）。

## 八、总结

**判定：WARN** —— G1-01~G1-11 全部无实质缺失、无占位符残留、无契约错位（0 阻断）；S1~S8 全过；CT-001~008 实质通过。4 项非阻塞建议（W-1~W-4）列出供用户确认后可继续进入代码生成阶段（B1-B7 后端 / F1-F4 前端）；建议项不修复亦可继续，其中 W-4 建议在 B 阶段裁决数据源。
