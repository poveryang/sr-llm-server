from app.schemas import PipelinePlan


class PlannerError(Exception):
    def __init__(self, code: str, message: str, detail: str = "") -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.detail = detail


def validate_pipeline_plan(plan: PipelinePlan, available_tools: list[str]) -> None:
    available = set(available_tools)
    for expected_step_id, step in enumerate(plan.pipeline, start=1):
        if step.step_id != expected_step_id:
            raise PlannerError(
                code="INVALID_PLAN",
                message="pipeline step_id 必须从 1 开始连续递增",
                detail=f"step_id={step.step_id}, expected={expected_step_id}",
            )
        if step.tool not in available:
            raise PlannerError(
                code="NO_AVAILABLE_TOOL",
                message="LLM 或 planner 选择了不可用工具",
                detail=f"tool={step.tool} 不在 available_tools 中",
            )

