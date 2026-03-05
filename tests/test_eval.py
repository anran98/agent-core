"""Tests for auto-eval scoring."""

import pytest
from unittest.mock import MagicMock, AsyncMock

from agent_core.eval.scorer import EvalScorer, EvalResult


class TestEvalResult:
    def test_defaults(self):
        r = EvalResult(trace_id="t1")
        assert r.trace_id == "t1"
        assert r.task_completion == 0.0
        assert r.tool_accuracy == 0.0
        assert r.scores == {}

    def test_overall_score(self):
        r = EvalResult(trace_id="t1", task_completion=0.8, tool_accuracy=0.6)
        # weighted average: task_completion * 0.6 + tool_accuracy * 0.4
        assert r.overall_score == pytest.approx(0.72)

    def test_overall_score_zero(self):
        r = EvalResult(trace_id="t1")
        assert r.overall_score == pytest.approx(0.0)


class TestEvalScorer:
    def test_score_task_completion_all_done(self):
        scorer = EvalScorer()
        tasks = [
            {"status": "done", "title": "Task 1"},
            {"status": "done", "title": "Task 2"},
        ]
        score = scorer.score_task_completion(tasks)
        assert score == pytest.approx(1.0)

    def test_score_task_completion_partial(self):
        scorer = EvalScorer()
        tasks = [
            {"status": "done", "title": "Task 1"},
            {"status": "todo", "title": "Task 2"},
            {"status": "in_progress", "title": "Task 3"},
            {"status": "done", "title": "Task 4"},
        ]
        # 2 done out of 4
        score = scorer.score_task_completion(tasks)
        assert score == pytest.approx(0.5)

    def test_score_task_completion_empty(self):
        scorer = EvalScorer()
        score = scorer.score_task_completion([])
        assert score == pytest.approx(0.0)

    def test_score_tool_accuracy_all_success(self):
        scorer = EvalScorer()
        tool_calls = [
            {"name": "echo", "output": {"result": "ok"}},
            {"name": "get_time", "output": {"time": "now"}},
        ]
        score = scorer.score_tool_accuracy(tool_calls)
        assert score == pytest.approx(1.0)

    def test_score_tool_accuracy_with_errors(self):
        scorer = EvalScorer()
        tool_calls = [
            {"name": "echo", "output": {"result": "ok"}},
            {"name": "bad_tool", "output": {"error": "unknown", "is_error": True}},
        ]
        score = scorer.score_tool_accuracy(tool_calls)
        assert score == pytest.approx(0.5)

    def test_score_tool_accuracy_empty(self):
        scorer = EvalScorer()
        score = scorer.score_tool_accuracy([])
        assert score == pytest.approx(1.0)  # no errors = perfect

    def test_evaluate_builds_result(self):
        scorer = EvalScorer()
        tasks = [{"status": "done", "title": "T1"}]
        tool_calls = [{"name": "echo", "output": {"result": "ok"}}]

        result = scorer.evaluate(
            trace_id="trace-1",
            tasks=tasks,
            tool_calls=tool_calls,
        )

        assert result.trace_id == "trace-1"
        assert result.task_completion == pytest.approx(1.0)
        assert result.tool_accuracy == pytest.approx(1.0)
        assert result.overall_score == pytest.approx(1.0)

    def test_report_to_langfuse(self):
        langfuse = MagicMock()
        scorer = EvalScorer(langfuse=langfuse)

        result = EvalResult(
            trace_id="trace-1",
            task_completion=0.8,
            tool_accuracy=1.0,
        )

        scorer.report(result)

        # Should call langfuse.score for each metric
        calls = langfuse.score.call_args_list
        assert len(calls) == 3  # task_completion, tool_accuracy, overall

        score_names = {c.kwargs["name"] for c in calls}
        assert "task_completion" in score_names
        assert "tool_accuracy" in score_names
        assert "overall" in score_names

    def test_report_without_langfuse(self):
        scorer = EvalScorer()
        result = EvalResult(trace_id="trace-1", task_completion=0.5, tool_accuracy=0.5)
        # Should not raise
        scorer.report(result)
