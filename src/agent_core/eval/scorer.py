"""Auto-eval scoring for agent runs, reported to Langfuse."""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class EvalResult:
    """Result of evaluating an agent run."""

    trace_id: str
    task_completion: float = 0.0
    tool_accuracy: float = 0.0
    scores: dict[str, float] = field(default_factory=dict)

    @property
    def overall_score(self) -> float:
        return self.task_completion * 0.6 + self.tool_accuracy * 0.4


class EvalScorer:
    """Scores agent run quality and reports to Langfuse."""

    def __init__(self, langfuse=None):
        self._langfuse = langfuse

    def score_task_completion(self, tasks: list[dict[str, Any]]) -> float:
        if not tasks:
            return 0.0
        done = sum(1 for t in tasks if t.get("status") == "done")
        return done / len(tasks)

    def score_tool_accuracy(self, tool_calls: list[dict[str, Any]]) -> float:
        if not tool_calls:
            return 1.0
        errors = sum(1 for tc in tool_calls if tc.get("output", {}).get("is_error"))
        return (len(tool_calls) - errors) / len(tool_calls)

    def evaluate(
        self,
        trace_id: str,
        tasks: list[dict[str, Any]],
        tool_calls: list[dict[str, Any]],
    ) -> EvalResult:
        result = EvalResult(
            trace_id=trace_id,
            task_completion=self.score_task_completion(tasks),
            tool_accuracy=self.score_tool_accuracy(tool_calls),
        )
        result.scores = {
            "task_completion": result.task_completion,
            "tool_accuracy": result.tool_accuracy,
            "overall": result.overall_score,
        }
        return result

    def report(self, result: EvalResult) -> None:
        if not self._langfuse:
            return
        for name, value in [
            ("task_completion", result.task_completion),
            ("tool_accuracy", result.tool_accuracy),
            ("overall", result.overall_score),
        ]:
            self._langfuse.score(
                trace_id=result.trace_id,
                name=name,
                value=value,
            )
