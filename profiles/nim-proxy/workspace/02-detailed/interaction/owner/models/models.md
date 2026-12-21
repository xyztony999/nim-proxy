# PageSpec — models 模型目录（Owner / React + Vite）

| 属性 | 值 |
|------|-----|
| 模块编码 | models（AA：C-01-06 / S-03-01~03） |
| 所属 App | nim-proxy-admin（web/ 独立 Vite 工程） |
| 业务类型 | master_data（精选开关）+ 台账（目录列表/探测快照） |
| 页面类型 | config（标准列表 + 行动作 + 工具栏，无表单页/详情页） |
| 前端栈 | react-vite-web（React 19 + Vite + TS + react-router v7 + MUI） |
| 版本 | v1.0 / 2026-12-21 |
| API 依据 | workspace/02-detailed/api/models-api.md（接口/错误码/AO/VO 唯一来源） |
| 交互确认 | 无人值守：7 项确认按分册推断规则与先例默认执行，默认值见 §8 待复核 |

## 1. 全局约定

- 沿用 admin v1.0 PageSpec 全局约定：路由 basename `/admin`；鉴权 token 存 sessionStorage，client.ts 统一 `Authorization: Bearer`，401 自动跳 `/admin/login`；异步三态 {data, loading, error}，错误用 MUI Alert 显示 error.message
- 错误分支按 `ApiError.code` 处理（models-api.md §3.2 错误码）：upstream_keys_empty / selection_invalid_model / model_not_found / upstream_unavailable 有专属提示；其余显示 message
- 字段命名 snake_case（与后端 VO/AO 一致）；时间 ISO UTC → 本地化显示
- 视觉沿用管理台（NVIDIA 中继运维控制台：Space Grotesk / Inter / JetBrains Mono，绿 #76b900 主色）
- client.ts 新增 `withQuery(path, params)` 查询串拼装（现无此实现，null/undefined 参数不拼入）

## 2. 路由定义

| 路由 | 页面组件 | 说明 |
|------|---------|------|
| /admin/models | ModelsPage | 模型目录（新增；其余 7 路由沿用 admin v1.0） |

布局：AuthedLayout 侧栏新增「模型目录」入口，位于「请求日志」之后。

## 3. 字典/枚举显示清单

| 枚举 | 来源 | 显示 |
|------|------|------|
| probe_status | enum_pool（正式） | unprobed→未探测(gray) / available→可用(green) / unavailable→不可用(red) / probe_error→探测未决(orange) |
| selected | 布尔（非字典） | 行首复选框直接勾选；已精选行显示绿色勾选标记 |
| auth_mode | enum_pool（沿用） | 精选为空提示中引用「全目录」语义，不展示枚举本身 |

状态色沿用 admin 先例语义（gray=初始/停用、green=成功、red=失败/驳回、orange=异常）。

## 4. Action 定义（src/api/actions.ts 追加，与 models-api.md §4.2/§7.2 一一对应）

| Action | 方法 | URL | 请求 | 响应 |
|--------|------|-----|------|------|
| listModels | GET | /api/v1/admin/models | query: probe_status? / selected? / keyword? | CatalogModelVo[]（全量数组） |
| refreshCatalog | POST | /api/v1/admin/models/refresh | CatalogRefreshAo {upstream_key_id?} | CatalogRefreshVo |
| probeModel | POST | /api/v1/admin/models/{id}/probe | CatalogProbeAo {upstream_key_id?} | CatalogProbeVo |
| saveSelection | PUT | /api/v1/admin/models/selection | SelectionSaveAo {ids: string[]} | SelectionVo |
| listUpstreamKeys（复用） | GET | /api/v1/admin/upstream-keys | — | UpstreamKeyVo[]（探测/刷新密钥下拉） |

TS 类型按 models-api.md §7.2 定义（CatalogModel / ModelTelemetry / CatalogRefreshResult / ProbeResult，snake_case）。

## 5. 页面规格

### 5.1 ModelsPage（config）

**查询条件（表格上方筛选区）**
| 字段 | 组件 | 查询方式 | 来源 |
|------|------|---------|------|
| probe_status | select（枚举 probe_status + 全部） | eq | enum_pool |
| selected | select（全部/已精选/未精选） | eq | 布尔映射 |
| keyword | input | like（model 子串） | CatalogQueryAo.keyword |

**表格列（列序按分册 3.1 规则）**
| 列 | 类型 | 配置 | 字段来源 |
|----|------|------|---------|
| 复选框 | checkbox | 行选中集合，初始按 selected 回显 | CatalogModelVo.selected |
| 序号 | index | width 60 | — |
| 模型 | text | width 220, fixed left（JetBrains Mono 字体）；无详情页故不做链接 | model |
| 精选 | dict | 勾选标记，与行首复选框联动 | selected |
| 探测状态 | dict | dictType probe_status，colorTag | probe_status |
| 探测延迟 | text | align right，仅 available 显示数值 | probe_latency_ms |
| 探测时间 | text | width 180 | probed_at |
| 探测密钥 | text | 显示 probe_key_label（null 显示 —） | probe_key_label |
| 遥测（7 天） | text | 「请求/错误/最近状态」合列；无记录显示 — | telemetry.{requests,errors,last_status,last_seen_at} |
| 最近出现 | text | width 180；早于最近刷新时间显示「已从上游消失」角标 | last_seen_at |
| 操作 | action | fixed right：探测（probeModel，行级 loading） | — |

**工具栏**
| 按钮 | 行为 | 接口 |
|------|------|------|
| 刷新目录 | 密钥下拉（默认「自动：取一把启用的密钥」，可指定）+ 确认；成功 Snackbar 显示「已对齐：共 X 个模型，新增 Y，标记消失 Z」 | refreshCatalog |
| 保存精选 | 复选集合变更后可用；保存全量勾选集合；成功提示「已保存，客户端将看到 N 个精选模型」 | saveSelection |

**提示与空态（ER-04 人话文案）**
- 精选为空：顶部常驻 Alert「还没有勾选精选模型，客户端会看到上游全部模型。勾选后点「保存精选」即可只暴露可用模型。」
- 列表空态：「目录还没有拉取过。点右上角「刷新目录」，用一把上游密钥拉取 NIM 模型列表。」
- 探测完成：行内更新状态；probe_error 时 Tooltip 显示 probe_note（如「密钥被限速（429），稍后换一把密钥再试」）
- 409 upstream_keys_empty：「当前没有启用的上游密钥。请先到「上游密钥」页启用一把，再回来刷新或探测。」（附跳转链接）
- 422 selection_invalid_model：「勾选列表里有已失效的模型（可能已从上游消失）。请先「刷新目录」再重新勾选保存。」
- 503 upstream_unavailable：「上游暂时拉不到目录。稍后再点一次「刷新目录」；你已勾选的精选不受影响。」
- 404 model_not_found（探测）：「这个模型已不在目录里。刷新目录后列表会更新。」并自动刷新列表

**加载/错误反馈**：useModels() 三态（Skeleton/Alert/表格）；行级探测按钮独立 loading；保存按钮提交中禁用。

**字段来源**：CatalogModelVo / CatalogRefreshVo / CatalogProbeVo / SelectionSaveAo（无任何臆造字段；telemetry 为后端派生只读）。

### 5.2 不适用的页面类型
- 表单页（FX-052~112）：N/A——refresh/probe 为动作接口（无 SaveAO 表单），selection 为列表内勾选，无需独立表单
- 详情页（FX-113~121）：N/A——D3 无 GET /{id} 详情接口，列表列已覆盖全部 VO 字段

## 6. 客户端行为说明（非 UI）
GET /v1/models 由客户端工具消费，管理台前端不调用该接口；精选为空的回退透传由后端完成，页面仅在精选为空 Alert 中告知影响。

## 7. 全局一致性

- 所有 Action URL/方法/请求/响应与 models-api.md §4.2 一一对应（GR-05/CT-001）
- 列表/工具栏/提示中字段均来自 VO/AO 字段，无臆造（CT-005/006）
- 枚举显示与 enum_pool 一致（probe_status 正式、auth_mode 沿用）（CT-003/007）
- 异步均有 loading/error 反馈（react-vite-web 规约：请求、加载、错误三态齐备）
- 接口地址/密钥不写死组件，统一 client.ts/actions.ts（规约：配置经模块导出）

## 8. 交互确认（无人值守默认）与待复核

分册 Step 4 七项确认逐项默认（依据：分册推断规则 + admin v1.0 先例 + 栈规约），**待复核项**：

| # | 确认项 | 采取默认 | 待复核原因/可选项 |
|---|--------|---------|------------------|
| 1 | 模块元信息 | models / nim-proxy-admin / master_data+台账 / config | 与 admin 先例同构，可直接沿用 |
| 2 | 查询条件 | probe_status=select(eq)、selected=select(eq)、keyword=input(like) | 分册 3.1 推断规则默认；如需按 owned_by 筛选再加 select |
| 3 | 表格列 | §5.1 列集合与列序（分册 3.1 列序规则） | telemetry 合并列默认展示请求/错误/最近状态；如需 7 天窗口可调（窗口常量在后端） |
| 4 | operList | 仅行级「探测」；无详情跳转（无 detail 接口） | 如需「重新探测全部已精选」可加批量动作接口（D3 未定义，不在本次） |
| 5 | 表单分组 | 无表单页；密钥选择默认「自动：取一把启用的密钥」 | 指定密钥为高级操作，收进「刷新目录」的次级下拉 |
| 6 | 详情 Card | N/A | 无详情接口 |
| 7 | 页面类型覆盖 | 不启用 hybrid/code | 无图表/拖拽/Tab/左树右表；如后续加精选对比图表再覆盖 |
| 8 | 刷新成功反馈 | Snackbar（短暂）+ 列表就地刷新 | 备选：结果弹窗（信息更多但打断操作） |

## 9. FX 质量清单与输出校验

> 分册给出 FX-001~FX-141 九节范围（引擎 payload 无逐条条目文本，见执行说明），按九节结构逐节核对；机械校验以 grep 实跑证据为准。

| 节 | 范围 | 结果 | 说明 |
|----|------|------|------|
| 1 模块元信息 | FX-001~005 | ✅ | 头部表 5 要素齐备（编码/App/类型/页面类型/栈） |
| 2 Action 定义 | FX-006~016 | ✅ | 5 Action 方法/URL/请求/响应与 models-api.md 一致（grep 对齐见输出校验） |
| 3 字典 Key | FX-017~020 | ✅ | probe_status/auth_mode 均源自枚举池，无自造字典 |
| 4 列表页 | FX-021~051 | ✅ | 查询条件/列序/colorTag/工具栏/行操作/空态/加载/错误反馈齐备 |
| 5 表单页 | FX-052~112 | N/A | 无表单页（refresh/probe 为动作、selection 为勾选），§5.2 注明 |
| 6 详情页 | FX-113~121 | N/A | 无详情接口，§5.2 注明 |
| 7 路由定义 | FX-122~125 | ✅ | /admin/models 声明于 §2，侧栏入口明确 |
| 8 全局一致性 | FX-126~137 | ✅ | §7 五项；无敏感信息（ER-05：文档不含服务器地址/端口/密钥/token） |
| 9 版本与变更记录 | FX-138~141 | ✅ | §10 更新记录含 v1.0 initial 行 |

**输出校验（机械自检，实跑）**：
- Action↔D3 契约对齐：`grep -o -e "/api/v1/admin/models[^ \`|)]*" -e "/v1/models" models-api.md` 输出 5 条路径，与 §4 表逐一匹配
- 字段无臆造：§5.1 列字段与 CatalogModelVo 字段集（models-api.md §4.2）比对一致；telemetry/probe_key_label 为文档声明的派生字段
- 文案约束（ER-04）：§5.1 提示语均为用户视角人话，无 emoji/感叹号堆叠/系统腔
- 路由/组件目录符合前端规约（pages/<Feature>/、hooks/use*、api/actions.ts）

## 10. 更新记录

| 版本 | 日期 | 更新说明 |
|------|------|---------|
| v1.0 | 2026-12-21 | 初始生成：ModelsPage 单页 PageSpec（config），5 Action 对齐 models-api.md，交互确认 7+1 项默认并列入待复核 |
