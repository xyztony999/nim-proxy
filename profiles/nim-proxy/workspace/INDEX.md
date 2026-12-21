---
# nim-proxy 工作区索引（schema 见 engine/01-pipeline-definition.md §4；
# 由 /profile create 初始化，流水线阶段状态随 /design、/feature、/validate 推进更新）
pipeline:
  - { id: models-arch, title: "models 架构设计（BA/AA/FL v1.1）", path: workspace/00-architecture/business-arch.md, status: complete, next: "Gate 2 WARN（2026-12-21，0 CRITICAL 不阻塞），models 模块 D0~F4+Gate2 全链完成，可交付" }
reference:
  - { title: 业务枚举池, path: workspace/01-solution/common-spec/04-business-enum.md }
  - { title: 公共枚举池, path: workspace/01-solution/common-spec/03-common-enums.md }
  - { title: 选择服务池, path: workspace/01-solution/common-spec/05-select-service-pool.md }
modules:
  - name: relay
    domain: core
    stages:
      requirement:  { status: complete, note: "D0-D2 完成（BA/AA/FL + PRD + 领域模型）" }
      api:          { status: complete, note: "D3 完成（api-admin.md 含 relay 透传/健康）" }
      interaction:  { status: complete, note: "中转无界面（N/A）" }
      backend:      { status: complete, note: "B 完成：app/ 包 + 管理 API + 双目标适配 + 14 测试通过" }
      frontend:     { status: complete, note: "F 完成：web/ React+Vite+TS，typecheck/lint/build 全过" }
      validation:   { status: complete, note: "Gate 2 PASS（2026-11-23，后端覆盖 89%）" }
    gates:
      gate1: { status: pass, note: "Gate 1 PASS（2026-11-23，报告 05-reports）" }
      gate2: { status: pass, note: "Gate 2 PASS（2 项 WARN：暗色模式/前端单测）" }
  - name: admin
    domain: supporting
    stages:
      requirement:  { status: complete, note: "D0-D2 完成（标准版管理台）" }
      api:          { status: complete, note: "D3 完成（api-admin.md）" }
      interaction:  { status: complete, note: "D4 完成（PageSpec owner/admin）" }
      backend:      { status: complete, note: "B 完成（管理 API + 遥测 + 仓储）" }
      frontend:     { status: complete, note: "F 完成（7 页面，门禁全过）" }
      validation:   { status: complete, note: "Gate 2 PASS（2026-11-23，后端覆盖 89%）" }
    gates:
      gate1: { status: pass, note: "Gate 1 PASS（2026-11-23，报告 05-reports）" }
      gate2: { status: pass, note: "Gate 2 PASS（2 项 WARN：暗色模式/前端单测）" }
  - name: models
    domain: supporting
    stages:
      requirement:  { status: complete, note: "2026-12-21 D0-D2 完成：BA/AA/FL v1.1 + prd-models.md（F-1~F-4 完备性通过）+ domain-model v1.1 Models 域；probe_status 入枚举池" }
      api:          { status: complete, note: "2026-12-21 D3 完成：models-api.md（4 管理接口 + /v1/models 精选回退 + 前端调用契约；M1~M5 全过，错误码 3 枚新增全局唯一，probe_status 定稿）" }
      interaction:  { status: complete, note: "2026-12-21 D4 完成：PageSpec owner/models（ModelsPage config 单页，5 Action 对齐契约；FX 九节核对+输出校验实跑全过；交互确认默认 8 项列待复核）" }
      backend:      { status: complete, note: "2026-12-21 B 完成：迁移 003_model_catalog.sql（app+workers 双份）+ 仓储契约 8 方法双实现（sqlite/d1）+ schemas/catalog.py + services/catalog.py + api/catalog.py（GET models/POST refresh/POST probe/PUT selection，挂 require_admin）+ RelayService 拦截 GET /v1/models（C-01-06 精选构造/空选回退透传/读失败 fail-open）+ tests/test_catalog.py 17 测试（service 对齐/快照/精选 + API 全链路 + 401/404/409/422/503 错误路径）；门禁全绿：compileall app tests workers + ruff 0 错 + pytest 66 通过（catalog 覆盖率 service 93%/api 100%）；偏差：目录时间戳 Z 格式带微秒（保 last_seen_at<refreshed_at 消失推导精确）、3 新错误码落 core/errors.py（沿用既有集中位，经 api/errors.py 映射）、probe 非 2xx 中 401/403/429/404/410 之外状态归 probe_error（未决语义）、D1 新方法无运行时测试（同既有先例）" }
      frontend:     { status: complete, note: "2026-12-21 F 完成：ModelsPage 单页（路由 /models，目录列表/刷新/探测/精选 4 Action 对齐 models-api.md §7.2，withQuery 入 client.ts），typecheck/lint/build 全过；前端无测试框架，0 测试（沿用 admin 先例）" }
      validation:   { status: complete, note: "Gate 2 WARN（2026-12-21，报告 05-reports/gate2-models-2026-12-21.md）：0 CRITICAL + 7 WARN（W-B1~B5/W-F1/前端 0 测试）+ pytest 本门控未复跑（B 阶段记录 66 通过）；AL-001~009 契约对齐全过；ER-04/ER-05 过（范围外观察 O-1 wrangler database_id、O-2 .gitignore 缺 .dev.vars）" }
    gates:
      gate1: { status: warn, note: "Gate 1 WARN（2026-12-21：0 阻断 + 4 建议项 W-1~W-4，报告 05-reports/gate1-models-2026-12-21.md，可进入 B/F）" }
      gate2: { status: warn, note: "Gate 2 WARN（2026-12-21：0 CRITICAL，可交付；WARN 明细与建议见 05-reports/gate2-models-2026-12-21.md §6）" }
---
