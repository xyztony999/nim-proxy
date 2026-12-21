# models 模块后端代码生成任务清单

> 创建时间：2026-12-21
> 设计文档：profiles/nim-proxy/workspace/02-detailed/api/models-api.md（D3 v1.0）+ prd-models.md v1.0
> 代码输出：D:/Project/nim-proxy（app/ 包 + workers/ 适配，沿用既有分层）
> 编排依据：python-fastapi backend-orchestrator（会话内执行）

## 数据层
- [x] T01 · 迁移 003_model_catalog.sql（app/repositories/migrations + workers/migrations 双份）+ 仓储契约扩展
  - base.py：list_model_catalog / get_model_catalog / upsert_model_catalog / set_model_selection / record_probe / list_selected_models / count_selected_models / model_telemetry_stats
  - sqlite.py + d1_repository.py 双实现（SQL 仅仓储层，全参数化）

## 代码生成
- [x] T02 · schemas/catalog.py（CatalogQueryAo/CatalogModelVo/CatalogRefreshAo|Vo/CatalogProbeAo|Vo/SelectionSaveAo|Vo + ProbeStatus StrEnum）+ 错误码（model_not_found 404 / upstream_keys_empty 409 / selection_invalid_model 422，挂入既有 core/errors.py 领域异常，经 api/errors.py 统一映射）
- [x] T03 · services/catalog.py（CatalogService：list_catalog / refresh_catalog / probe_model / save_selection；时间统一 Z 格式；出站经注入 HttpClient）
- [x] T04 · api/catalog.py（GET /api/v1/admin/models、POST /refresh、POST /{id}/probe、PUT /selection，挂 require_admin）+ RelayService 内拦截 GET /v1/models（C-01-06 精选/回退，fail-open）+ deps.py get_catalog_service + main.py 注册
- [~] T05 · 基础设施 — 跳过：无新增 env/中间件/后台任务/lifespan 资源（D3 §3.4：沿用 NIM_UPSTREAM、NVIDIA_API_KEYS）

## 测试与验证
- [x] T06 · tests/test_catalog.py（service 层对齐/快照/精选语义 + API 全链路 refresh→list→probe→selection→/v1/models 精选与回退 + 错误路径 401/404/409/422/503）
- [x] T07 · 合规检查（backend-rules §8 C1~C12 grep + python -m compileall + python -m pytest）
