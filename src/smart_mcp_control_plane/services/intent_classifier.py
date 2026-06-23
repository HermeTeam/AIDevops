from __future__ import annotations

import re

from smart_mcp_control_plane.domain.models import IntentClassificationResult, PolicyMode


class IntentClassifier:
    _budget_pattern = re.compile(r"(?:\$|usd\s*)?(\d{2,6})\s*(?:/|per\s*)?(?:month|monthly|месяц)", re.IGNORECASE)
    _provider_patterns = {
        "digital-ocean": ["digital ocean", "digitalocean", " droplet", " app platform", " spaces", " doks"],
        "google-cloud": ["gcp", "google cloud"],
        "azure": ["azure"],
        "hetzner": ["hetzner"],
        "alibaba-cloud": ["alibaba", "aliyun"],
        "aws": ["aws", "amazon web services"],
    }

    def __init__(self, *, available_provider_ids: list[str] | None = None, default_provider_id: str = "") -> None:
        self.available_provider_ids = available_provider_ids or []
        self.default_provider_id = default_provider_id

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

        provider = self._detect_provider(text)
        ambiguity_flags: list[str] = []
        clarification_questions: list[str] = []

        if provider and self.available_provider_ids and provider not in self.available_provider_ids:
            ambiguity_flags.append("unsupported_provider_for_mvp")
            clarification_questions.append(
                f"Provider '{provider}' is not currently available. Choose one of the configured providers or уточните допустимый вариант."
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
            provider_confidence=0.9 if provider else 0.35,
            provider_selection_source="rule_based" if provider else "fallback",
            provider_ambiguity_flags=list(ambiguity_flags),
            ambiguity_flags=ambiguity_flags,
            clarification_questions=clarification_questions,
            extracted_keywords=sorted({word for word in text.split() if len(word) > 3})[:12],
        )

    def _detect_provider(self, text: str) -> str:
        for provider_id, patterns in self._provider_patterns.items():
            if self.available_provider_ids and provider_id not in self.available_provider_ids:
                continue
            if any(pattern in text for pattern in patterns):
                return provider_id
        return self.default_provider_id if self.default_provider_id in self.available_provider_ids else ""
