from __future__ import annotations

from app.schemas import EngineNode, PipelinePlan
from app.tool_registry import get_tool_metadata
from app.validators import PlannerError


def plan_to_engine_nodes(plan: PipelinePlan) -> list[EngineNode]:
    nodes: list[EngineNode] = []
    for step in plan.pipeline:
        metadata = get_tool_metadata(step.tool)
        if metadata is None:
            raise PlannerError(
                code="TOOL_REGISTRY_MISSING",
                message="工具未注册 engine 节点映射",
                detail=f"tool={step.tool} 在 tool_registry 中不存在",
            )

        default_params = metadata.get("default_params", {})
        node_config = {**default_params, **step.params}
        nodes.append(
            EngineNode(
                step_id=step.step_id,
                tool=step.tool,
                node_type=str(metadata.get("engine_node_type", "")),
                node_config=node_config,
                reason=step.reason,
            )
        )
    return nodes
