from fastapi import APIRouter, Depends

from app.config import get_settings
from app.planner import PipelinePlanner
from app.schemas import HealthResponse, PlanRequest, PlanResponse
from app.security import require_api_token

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
    "/plan",
    response_model=PlanResponse,
    dependencies=[Depends(require_api_token)],
)
async def plan(payload: PlanRequest) -> PlanResponse:
    return await planner.plan(payload)
