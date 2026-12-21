"""Model catalog governance API (Owner-guarded) — models-api.md §4.2."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import get_catalog_service, require_admin
from app.schemas.catalog import (
    CatalogModelVo,
    CatalogProbeAo,
    CatalogProbeVo,
    CatalogQueryAo,
    CatalogRefreshAo,
    CatalogRefreshVo,
    SelectionSaveAo,
    SelectionVo,
)
from app.services.catalog import CatalogService

router = APIRouter(prefix="/api/v1/admin/models", dependencies=[Depends(require_admin)])


@router.get("", response_model=list[CatalogModelVo])
async def list_models(
    ao: CatalogQueryAo = Depends(),
    catalog: CatalogService = Depends(get_catalog_service),
) -> list[CatalogModelVo]:
    return await catalog.list_catalog(ao)


@router.post("/refresh", response_model=CatalogRefreshVo)
async def refresh_catalog(
    ao: CatalogRefreshAo | None = None,
    catalog: CatalogService = Depends(get_catalog_service),
) -> CatalogRefreshVo:
    return await catalog.refresh_catalog(ao or CatalogRefreshAo())


@router.post("/{entry_id}/probe", response_model=CatalogProbeVo)
async def probe_model(
    entry_id: str,
    ao: CatalogProbeAo | None = None,
    catalog: CatalogService = Depends(get_catalog_service),
) -> CatalogProbeVo:
    return await catalog.probe_model(entry_id, ao or CatalogProbeAo())


@router.put("/selection", response_model=SelectionVo)
async def save_selection(
    ao: SelectionSaveAo,
    catalog: CatalogService = Depends(get_catalog_service),
) -> SelectionVo:
    return await catalog.save_selection(ao)
