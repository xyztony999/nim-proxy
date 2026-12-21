# Gate 2 验证报告 — 代码→交付门控

**模块**：models（模型目录治理 + 客户端 /v1/models 精选/回退）
**扫描路径**：后端 `D:\Project\nim-proxy`（app/ tests/ workers/）；前端 `{stack.frontend_root}`＝仓内未声明独立代码根，前端产物在仓内 `web/`（profile.yaml 以 `npm --prefix web` 进入）
**扫描时间**：2026-12-21
**激活链规则**：engine-rules（ER-01~05 / GR-01~06）⊕ python-fastapi backend-rules（C-01~C-12 等价检查，替代 Java BE-xx 清单）⊕ react-vite-web frontend-rules（R1~R6，替代 FE-xx 清单）⊕ 业务规则（未声明）
**登记契约**：workspace/02-detailed/api/models-api.md v1.0（本次交付唯一新增契约；api-admin.md 属 admin/relay 模块，沿用 2026-11-23 Gate 2 结论）

---

## 0. 脚本确定性检查（构建门禁 GR-02）

| 检查 | 命令 | 结果 | 判定说明 |
|------|------|------|----------|
| 后端编译（脚本实跑） | `python -m compileall -q models` | exitCode=0 | **空转通过**：仓根不存在 `models` 目录（ls 核实），该命令未编译任何文件。仓内 `profiles/python-fastapi/profile.yaml` 已注明业务模块名不是编译单元，固定编译单元为 app+workers+tests |
| 后端编译（补跑，本检查员） | `python -m compileall -q app workers tests` | exit=0 | **有效通过**：交付代码（含 tests/、workers/）全部字节码编译通过 |
| 前端构建（脚本实跑） | `npm run build`（=web/package.json `"build": "tsc -b && vite build"`） | exitCode=0 | **通过**：含 `tsc -b` 类型检查（web/package.json:8） |

---

## 1. 后端规则扫描（python-fastapi backend-rules，12 项 CRITICAL）

扫描范围：本次交付文件 app/api/catalog.py、app/schemas/catalog.py、app/services/catalog.py、app/repositories/{base.py,sqlite.py,migrations/003_model_catalog.sql}、app/adapters/d1_repository.py、app/services/relay.py（/v1/models 拦截段）、app/api/{deps.py,errors.py}、app/main.py、app/core/errors.py、workers/migrations/003_model_catalog.sql、tests/test_catalog.py；全仓 grep 以 app/ 为界复核。

| 编号 | 检查项 | 结果 | 违规文件 |
|------|--------|------|----------|
| C-01 | 无 shell 拼接执行 | PASS | - （`grep -rnE "shell\s*=\s*True\|os\.system\(\|os\.popen\(" --include="*.py" app` 0 命中；subprocess 无使用） |
| C-02 | 无 SQL 字符串拼接 | PASS | - （`execute(f"…` 与 SQL 关键字拼接两类 grep 均 0 命中；目录列表筛选 where 子句为静态片段 + `?` 参数元组，sqlite.py:312-323 / d1_repository.py:278-289） |
| C-03 | 无硬编码凭据 | PASS | - （凭据 grep 0 命中；密钥一律经 Config/仓储注入，catalog.py:158/227 仅运行期取 `key['secret']`） |
| C-04 | SQL 只在 repositories 层 | PASS* | - （SQL 命中仅 app/repositories/sqlite.py 与 app/adapters/d1_repository.py。d1_repository.py 位于 adapters/ 系 backend-rules §6b 双目标运行时的**规定放置**——"Workers 实现 = D1"，为 ADR-009/010 既定架构，INDEX.md:41 B 阶段记录同口径；语义上 SQL 仍收敛于两个仓储实现，services/schemas/api 无 SQL） |
| C-05 | 无异常吞噬 | PASS | - （裸 `except:` 0 命中；`except Exception` 命中 14 处逐一核对，均带 `# noqa: BLE001` 理由注释且 `log.exception(...)` 记录——models 新增 3 处：catalog.py:99/161/232、relay.py:51，语义分别为遥测降级、503 转换、probe_error 业务结果、fail-open 回退，全部有对应测试） |
| C-06 | async 无阻塞调用 | PASS | - （app/api、app/services 中 `requests./urllib.request/time.sleep/sqlite3.connect/open(` 0 命中；sqlite 访问经 `run_in_threadpool` 下沉，sqlite.py:566-594） |
| C-07 | 输入服务端校验 | PASS | - （4 端点全部 Pydantic AO：CatalogQueryAo keyword≤128+枚举约束、SelectionSaveAo ids 十六进制 32 位 pattern+去重校验器 schemas/catalog.py:11/88-95；probe 路径 id 由服务层存在性校验 404 model_not_found） |
| C-08 | 受保护路由有鉴权依赖 | PASS | - （catalog 路由整体挂 `dependencies=[Depends(require_admin)]` app/api/catalog.py:20；GET /v1/models 在 enforced 模式经 RelayService 客户端密钥校验 relay.py:67-77，relay_only 放行为契约 §3.3 明示口径） |
| C-09 | 密钥不得明文出现在日志/响应 | PASS | - （`log.*(key|token|secret)` 命中仅 relay.py:186 为状态码轮换日志无密钥值；Vo 字段无 secret；probe_key_label 为 join 派生标签） |
| C-10 | 业务代码不读裸环境变量 | PASS | - （os.getenv/os.environ 仅 app/core/config.py:53/75，规则允许位） |
| C-11 | 编译 + 测试全绿 | **WARN** | - 编译：本检查员补跑 `python -m compileall -q app workers tests` exit=0 ✔。**pytest 本次门控未运行**（本 ask 确定性检查仅含 compileall+npm build；按 ask 约束不自行重跑全量套件）。B 阶段记录（INDEX.md:41）：pytest 66 通过、catalog 覆盖率 service 93% / api 100%。已按 GR-04 降级口径核实：测试代码编译通过（compileall 含 tests/）且测试逻辑与 Controller 路径 + AO 字段一致（tests/test_catalog.py 全文核对，路径/错误码/字段与 app/api/catalog.py、schemas/catalog.py 一致） |
| C-12 | 业务代码平台无关（双目标） | PASS | - （`^(from\|import) (workers\|js\|pyodide\|httpx)\b` 在 services/schemas 0 命中；出站 HTTP 经注入 HttpClient，目录拉取/探测均走 `self._http`，catalog.py:153/223；迁移 SQL 服务器/D1 双份同步——diff 仅头注释差异） |

### 🟡 WARNING 级（非阻断）

| # | 条目 | 说明 |
|---|------|------|
| W-B1 | §1.1 公开类/函数 docstring | `CatalogService` 类及部分公开方法无 docstring（catalog.py:83，模块头有职责说明、方法有分区注释）。建议补一句话说明 |
| W-B2 | §3 services 禁 import starlette | app/services/relay.py:12-13 引 starlette Response/StreamingResponse——流式应答既定架构（前次 Gate 2 已放行的先例），本次新增的 /v1/models 拦截段（relay.py:84-85）沿用同一返回通道；非本次引入的回归 |
| W-B3 | D1 新方法无运行时测试 | d1_repository.py 8 个 catalog 方法无 D1 运行时测试（B 阶段已记录，与既有 8 方法先例同口径）；迁移 SQL 双份 diff 核对仅头注释差异，DDL 一致 |
| W-B4 | 探测状态分类为契约超集 | 契约 §4.2 列 401/403/429/超时→probe_error；代码将 2xx/404/410 之外的**所有**状态归 probe_error（catalog.py:236-241，含注释说明"undetermined statuses"）。B 阶段已记录为未决语义偏差；行为保守（不会误标 unavailable），建议回写契约 §4.2 或按契约收窄 |
| W-B5 | 时间戳精度偏差 | 契约 §3.4/示例为秒级 Z；实现为带微秒 Z（catalog.py:43-49），服务于 last_seen_at<refreshed_at 消失推导的精确性。B 阶段已记录；前端经 fmtLocal 展示不受影响，建议契约 §4.1 补注精度 |

## 2. 前端规则扫描（react-vite-web frontend-rules R1~R6）

**范围说明**：`{stack.frontend_root}` 仓内未声明独立前端代码根；实际前端工程根为 `web/`（react-vite-web profile.yaml 注明 `npm --prefix web` 进入）。按仓内实际产物扫描，页面 web/src/pages/Models.tsx、路由 web/src/App.tsx:43、侧边栏 web/src/components/Layout.tsx:28、API 客户端 web/src/api/{actions,client,types}.ts。

| 编号 | 检查项 | 结果 | 证据 |
|------|--------|------|------|
| R1 | typecheck 与 lint 通过；build 成功为准 | **WARN** | build（含 tsc -b）由脚本实跑 exitCode=0 ✔；**eslint 本次门控未运行**（不属于 build 命令；F 阶段记录 lint 全过，INDEX.md:42）。建议交付前 CI 复跑 |
| R2 | 组件内禁止写死接口地址/密钥 | PASS | Models.tsx 无任何 URL/密钥字面量；统一经 actions.ts（BASE="/api/v1/admin"，actions.ts:19）与 client.ts apiFetch（Bearer 取 sessionStorage） |
| R3 | 异步交互有加载/错误两态 | PASS | 列表 useApi 三态（Models.tsx:103-111，loading→Loading 组件、error→Alert+重试 234-244）；刷新 Dialog 按钮 disabled=refreshing（396-415）；行级探测 busy（169-188）；保存 saving 禁用（256）；所有失败分支均有可见提示，无静默失败 |
| R4 | 暗色模式默认适配 | PASS | 全部颜色经 MUI 语义 token（background.paper/text.secondary/divider/success.main/error.main/warning.main），无硬编码色值 |
| R5 | 依赖变更走锁定文件 | PASS | 本次未改 web/package.json 依赖；新增仓根 package.json 仅脚本转发、声明无依赖（package.json:5），无需 lockfile |
| R6 | 用户可见文案自然（ER-04） | PASS | 逐句核对 Models.tsx 全部 toast/Alert/空态/按钮：均"结果+下一步"式（如 199-206 引导去密钥页启用、207-208 说明可重试且精选不受影响、269-271 空精选解释回退语义）；emoji/感叹号/空洞夸赞/系统腔 grep（含全角！、emoji 区段、"太棒""恭喜""操作成功完成"）0 命中 |

## 3. 测试覆盖与 GR-03/GR-04

| 层级 | 覆盖率 | 达标 | 说明 |
|------|--------|------|------|
| 后端 Service 层 | 93%（B 阶段记录） | 按记录达标 | 本次门控未复跑 pytest-cov（ask 范围限定） |
| 后端 API 层 | 100%（B 阶段记录） | 按记录达标 | 同上 |
| 前端组件 | 0 测试 | WARN | 沿用 admin 先例无前端测试框架（INDEX.md:42 已记录） |

- **GR-03（新增接口必补 E2E）PASS**：tests/test_catalog.py 17 个测试覆盖完整链路——refresh→list→probe→selection→GET /v1/models 精选构造→空选回退透传→fail-open（test_catalog_full_chain:188-269、test_v1_models_fail_open_on_storage_error:372-383）+ 401/404/409/422/503 全部错误路径（181-185、282-355）；新增子资源 /v1/models 拦截同样有专测（358-369）
- **GR-04（测试代码编译 + 逻辑一致）PASS**：`python -m compileall -q app workers tests` exit=0（本检查员实跑）；测试内路径/AO 字段/错误码与实现逐项核对一致（如 409 upstream_keys_empty 顺序断言 test_catalog.py:303-315 对应 catalog.py:177-181 先查条目再取钥，与契约 §4.2 校验顺序一致）

## 4. 前后端接口对齐（GR-05，契约 models-api.md v1.0 ↔ 代码两端）

| 编号 | 检查项 | 结果 | 证据 |
|------|--------|------|------|
| AL-001 | Controller 路径 vs API 文档 | PASS | 契约 §4.2 五接口 ↔ app/api/catalog.py:23/31/39/48（GET ""、POST /refresh、POST /{entry_id}/probe、PUT /selection，前缀 /api/v1/admin/models）+ relay.py:81（GET /v1/models 于 /v1 catch-all 前段拦截，不新增保留前缀） |
| AL-002 | 前端 Action 路径 vs Controller 路径 | PASS | actions.ts:96-103 四 Action URL 与后端路由逐一相同（listModels→GET ${BASE}/models、refreshCatalog→POST /models/refresh、probeModel→POST /models/${id}/probe、saveSelection→PUT /models/selection）；withQuery 已按契约 §7.2 落 client.ts:27-36（boolean "false" 经 String() 保留） |
| AL-003 | DTO 字段 vs 前端 VO 字段 | PASS | CatalogModelVo↔CatalogModel（schemas/catalog.py:40-56 ↔ types.ts:103-120）、CatalogRefreshVo↔CatalogRefreshResult、CatalogProbeVo↔ProbeResult、SelectionVo↔内联类型、CatalogQueryAo/RefreshAo/ProbeAo/SelectionSaveAo↔actions 参数——字段名/可空性/类型逐字段一致，snake_case |
| AL-004 | 枚举值前后端一致 | PASS | probe_status 四值 unprobed/available/unavailable/probe_error：后端 StrEnum（schemas/catalog.py:14-20）= 前端 union（types.ts:94）= 枚举池 04-business-enum.md:23-26；auth_mode 沿用 schemas/common.py |
| AL-005 | 错误码前端可识别 | PASS | 新增 3 码后端定义于 core/errors.py:48-60（404 model_not_found、409 upstream_keys_empty、422 selection_invalid_model）经 api/errors.py:27-29 统一映射 `{error:{code,message,details[]}}`；前端 ApiError.code 分支处理 4 码（Models.tsx:175/199/207/224），提示文案与契约 §7.3 语义一致 |
| AL-006 | 客户端精选构造体 vs 契约 §4.2 | PASS | relay.py:279-290：`{object:"list",data:[{id,object:"model",created,owned_by}]}`，created 缺省 0、owned_by 缺省 "nvidia"、按 model 升序、data 仅 selected=1（仓储 SQL sqlite.py:418-422）；测试断言逐字段一致（test_catalog.py:241-250） |
| AL-007 | 仓储契约 vs 契约 §4.2 | PASS | 契约 8 方法全部落位：base.py:56-74 Protocol + sqlite.py:299-459 + d1_repository.py:263-419 双实现（grep 双向核对齐全） |
| AL-008 | DDL vs 契约 §5.2 | PASS | app/repositories/migrations/003_model_catalog.sql:4-22 与契约 DDL 字段/约束/索引（UNIQUE(model) + idx_model_catalog_selected）一致；workers/migrations/003_model_catalog.sql 镜像（diff 仅头注释） |
| AL-009 | 前端交互 vs 契约 §7.3/§7.4 | PASS | 密钥下拉复用 listUpstreamKeys 含"自动：取一把启用的密钥"缺省项（Models.tsx:82）；探测 404 后 reload 列表（175-177）；保存失败不更新本地勾选（224-228 本地 selection 仅成功后经 reload 重置 131-134）；精选为空提示（268-272）对齐 §7.4 |

**契约偏差（已记录级，非对齐失败）**：W-B4 探测状态超集、W-B5 时间戳微秒精度，均已在 INDEX.md:41 B 阶段记录，见 §1 WARNING 表。

## 5. 引擎机制条目

| 条目 | 结果 | 证据 |
|------|------|------|
| GR-01 激活层规则扫描已执行 | PASS | 本报告 §1~§4 全量执行，CRITICAL 0 违规 |
| GR-02 编译必过 | PASS | 脚本 npm build exitCode=0；本检查员补跑 `python -m compileall -q app workers tests` exit=0（脚本原命令 `compileall -q models` 空转，见 §0） |
| GR-03 E2E 必补 | PASS | §3 |
| GR-04 测试编译+逻辑一致 | PASS | §3（pytest 未在本门控运行，已按降级口径核实并在此声明） |
| GR-05 契约逐一 对齐 | PASS | §4，AL-001~009 全过 |
| GR-06 对齐结果在标记前端完成前记录 | PASS | 本次检查即记录载体（本报告 + INDEX 更新）；F 阶段 INDEX 注已先行记录 4 Action 对齐 |
| ER-04 人话文案 | PASS | 后端用户可见消息（catalog.py 中文业务提示、deps.py:82-83、errors 映射文案）与前端全部文案逐句核对：直白、说结果与下一步、无 AI 味（§2 R6 证据）；grep 0 命中 |
| ER-05 敏感信息零明文 | PASS（含范围外观察） | 交付文件清单敏感模式 grep 0 命中；测试夹具密钥均为合成值（conftest.py:8 `ADMIN="test-admin"`、test_catalog.py:42 `"nvapi-"+"x"*30`、`:239 sk-client`、`upstream.test` 保留测试域）；git 仅跟踪 .env.example；`.wrangler/` 本地存在但已 gitignore。**范围外观察 O-1**：wrangler.jsonc（前序交付已跟踪，本次未改动）含真实 D1 database_id，建议 owner 确认是否移入本地配置；**O-2**：.gitignore 未列 `.dev.vars`（当前不存在该文件，建议预防性加入） |

## 6. 总结

**判定**：WARN

- 通过：CRITICAL 24 项（后端 11/12 PASS + C-11 编译半项 + 前端 5/6 + 引擎机制 8）+ 对齐 AL 9 项全过
- CRITICAL 违规：0 项
- WARN：7 项（W-B1 docstring、W-B2 starlette 先例、W-B3 D1 无运行时测试、W-B4 探测状态超集、W-B5 时间戳精度、W-F1 eslint 未在本门控复跑、T-3 前端 0 测试）+ 2 项范围外观察（O-1 wrangler database_id、O-2 .gitignore 缺 .dev.vars）+ 1 项声明（pytest 未在本门控运行，B 阶段记录 66 通过）
- 无阻断项，可交付。W-B4/W-B5 建议下一交付回写契约；O-1/O-2 建议 owner 在发版前确认
