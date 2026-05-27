from __future__ import annotations

import re

from smart_mcp_control_plane.domain.models import IntentClassificationResult, PolicyMode


class IntentClassifier:
    _budget_pattern = re.compile(r"(?:\$|usd\s*)?(\d{2,6})\s*(?:/|per\s*)?(?:month|monthly|месяц)", re.IGNORECASE)

    def classify(self, prompt: str) -> IntentClassificationResult:
        text = prompt.lower()
        budget_match = self._budget_pattern.search(text)
        budget = int(budget_match.group(1)) if budget_match else None

        if any(token in text for token in ["security", "audit", "review iam", "public bucket"]):
            intent = "security_review"
        elif any(token in text for token in ["cost", "budget", "bill", "spend"]):
            intent = "cost_estimate"
        elif any(token in text for token in ["inventory", "discover", "discovery"]):
            intent = "cloud_inventory"
        else:
            intent = "architecture_planning"

        if any(token in text for token in ["media", "upload", "uploads"]):
            workload = "media_upload_app"
        elif any(token in text for token in ["ai", "llm", "gpu", "embedding"]):
            workload = "ai_backend"
        else:
            workload = "saas_web_app"

        provider = "aws"
        ambiguity_flags: list[str] = []
        clarification_questions: list[str] = []

        if "azure" in text or "gcp" in text or "google cloud" in text:
            ambiguity_flags.append("unsupported_provider_for_mvp")
            clarification_questions.append(
                "MVP поддерживает только AWS-first workflow. Уточните, допустим ли AWS-план вместо multicloud parity."
            )

        if any(token in text for token in ["apply", "delete", "destroy", "prod change"]):
            ambiguity_flags.append("mutating_request_detected")
            clarification_questions.append(
                "Система работает только в plan-only/review-first режиме и не выполняет direct apply."
            )

        confidence = 0.92 if not ambiguity_flags else 0.61

        return IntentClassificationResult(
            intent=intent,
            cloud_provider=provider,
            workload_type=workload,
            risk_mode=PolicyMode.plan_only,
            budget_limit_monthly=budget,
            confidence=confidence,
            ambiguity_flags=ambiguity_flags,
            clarification_questions=clarification_questions,
            extracted_keywords=sorted({word for word in text.split() if len(word) > 3})[:12],
        )
