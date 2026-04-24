from fastapi import APIRouter, Depends

from app.config import get_settings
from app.engine_adapter import plan_to_engine_nodes
from app.planner import PipelinePlanner
from app.schemas import (
    ErrorInfo,
    HealthResponse,
    PlanEngineNodesResponse,
    PlanPipelineRequest,
    PlanPipelineResponse,
)
from app.security import require_api_token
from app.validators import PlannerError

router = APIRouter()
planner = PipelinePlanner()


@router.get("/healthz", response_model=HealthResponse)
async def healthz() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(
        ok=True,
        service=settings.service_name,
        version=settings.plan_version,
    )


@router.post(
    "/plan_pipeline",
    response_model=PlanPipelineResponse,
    dependencies=[Depends(require_api_token)],
)
async def plan_pipeline(payload: PlanPipelineRequest) -> PlanPipelineResponse:
    return await planner.plan(payload)


@router.post(
    "/plan_engine_nodes",
    response_model=PlanEngineNodesResponse,
    dependencies=[Depends(require_api_token)],
)
async def plan_engine_nodes(payload: PlanPipelineRequest) -> PlanEngineNodesResponse:
    settings = get_settings()
    planned = await planner.plan(payload)
    if not planned.ok:
        return PlanEngineNodesResponse(
            ok=False,
            request_id=payload.request_id,
            plan_version=settings.plan_version,
            nodes=None,
            error=planned.error,
        )

    try:
        nodes = plan_to_engine_nodes(planned.plan)
    except PlannerError as exc:
        return PlanEngineNodesResponse(
            ok=False,
            request_id=payload.request_id,
            plan_version=settings.plan_version,
            nodes=None,
            error=ErrorInfo(code=exc.code, message=exc.message, detail=exc.detail),
        )

    return PlanEngineNodesResponse(
        ok=True,
        request_id=payload.request_id,
        plan_version=settings.plan_version,
        nodes=nodes,
        error=None,
    )

