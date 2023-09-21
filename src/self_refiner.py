"""SelfRefiner avec support async."""
from __future__ import annotations
from ..core.types import EvaluationResult, RefinementResult
from ..evaluator import Evaluator
from ..providers.base import LLMProvider
from ..scoring import global_weighted_score


class SelfRefiner:
    def __init__(
        self,
        model: str = "claude-3-5-sonnet-20241022",
        provider: LLMProvider | None = None,
        evaluator: Evaluator | None = None,
        convergence_threshold: float = 0.02,
        verbose: bool = False,
    ):
        from ..providers import get_provider
        self.model = model
        self.provider = provider or get_provider(model)
        self.evaluator = evaluator or Evaluator(model=model, target_provider=self.provider)
        self.convergence_threshold = convergence_threshold
        self.verbose = verbose

    def refine(self, prompt: str, iterations: int = 2) -> RefinementResult:
        current = self.evaluator.evaluate(prompt)
        history = [current]
        initial = current
        improvement_count = 0
        prev_score = global_weighted_score(current).overall_score

        for i in range(iterations):
            refined_response = self._refine_once(prompt, current)
            current = self.evaluator.evaluate(prompt, response=refined_response)
            history.append(current)
            new_score = global_weighted_score(current).overall_score
            delta = new_score - prev_score
            if delta > 0:
                improvement_count += 1
            if abs(delta) < self.convergence_threshold:
                return RefinementResult(initial=initial, final=current, iterations=i + 1,
                                        history=history, improvement_count=improvement_count, converged=True)
            prev_score = new_score

        return RefinementResult(initial=initial, final=current, iterations=iterations,
                                history=history, improvement_count=improvement_count, converged=False)

    def _refine_once(self, prompt: str, evaluation: EvaluationResult) -> str:
        feedback = "\n\n".join(
            f"### {dim.value.upper()} ({c.score:.2f})\nIssues: {', '.join(c.issues) or 'none'}\nSuggestions: {', '.join(c.suggestions) or 'none'}"
            for dim, c in evaluation.critiques.items() if c.issues or c.suggestions
        ) or "No specific issues — refine for clarity."
        return self.provider.complete(
            f"Improve this response based on critic feedback.\n\nPROMPT:\n{prompt}\n\nPREVIOUS RESPONSE:\n{evaluation.response}\n\nFEEDBACK:\n{feedback}\n\nRespond with the improved response only.",
            max_tokens=1024,
        )
