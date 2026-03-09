"""OpenAI-backed structured extractor with deterministic safety fallbacks."""

from __future__ import annotations

from app.config import settings
from app.domain.enums import ChatState, Intent
from app.domain.models import ChatSlots, LLMTurnResult
from app.llm.prompts import build_extraction_prompt
from app.llm.schemas import LLMExtractionSchema, empty_turn_result
from app.utils.logging import get_logger

try:
    from openai import AsyncOpenAI
except Exception:  # pragma: no cover - optional dependency in some test environments
    AsyncOpenAI = None  # type: ignore[assignment]

logger = get_logger(__name__)

_SYSTEM_PROMPT = (
    "You extract structured data for a deterministic HVAC WhatsApp backend. "
    "Never generate user-facing responses."
)


class OpenAIExtractor:
    """Wrapper over OpenAI structured parsing for free-text extraction."""

    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        self.api_key = (api_key if api_key is not None else settings.openai_api_key).strip()
        self.model = (model if model is not None else settings.openai_model).strip() or "gpt-4o-mini"

        self._client: AsyncOpenAI | None = None
        if self.api_key and AsyncOpenAI is not None:
            self._client = AsyncOpenAI(api_key=self.api_key)
        elif self.api_key and AsyncOpenAI is None:
            logger.warning("OPENAI_API_KEY provided but openai package is not installed.")

    @property
    def is_configured(self) -> bool:
        return bool(self._client and self.model)

    async def extract(
        self,
        *,
        current_state: ChatState,
        current_intent: Intent | None,
        current_slots: ChatSlots,
        latest_user_message: str | None,
    ) -> LLMTurnResult:
        """Extract structured fields for this turn only.

        This method never returns response text and never decides state transitions.
        """
        if not self.is_configured or self._client is None:
            logger.debug("OpenAI extractor unavailable; returning empty extraction.")
            return empty_turn_result()

        prompt = build_extraction_prompt(
            state=current_state,
            intent=current_intent,
            session_slots=current_slots,
            user_message=latest_user_message,
        )

        try:
            completion = await self._client.beta.chat.completions.parse(
                model=self.model,
                temperature=0.0,
                messages=[
                    {"role": "system", "content": _SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                response_format=LLMExtractionSchema,
            )

            parsed = completion.choices[0].message.parsed
            if parsed is None:
                logger.warning("OpenAI extractor returned no parsed payload.")
                return empty_turn_result()

            if isinstance(parsed, LLMExtractionSchema):
                return parsed.to_turn_result()

            schema = LLMExtractionSchema.model_validate(parsed)
            return schema.to_turn_result()
        except Exception as exc:
            logger.warning("OpenAI extraction failed; returning empty result. error=%s", exc)
            return empty_turn_result()
