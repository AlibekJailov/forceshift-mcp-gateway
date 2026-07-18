"""
ForceShift v2.0 — Dependency Injection Interfaces.

Abstract Base Classes defining contracts for all external services.
The Omni-Prism pipeline depends ONLY on these abstractions,
never on concrete implementations (Stripe, Supabase, Gemini SDK).

This enables:
  - 100% unit test coverage via MockBillingClient, MockDatabaseClient, etc.
  - Swapping providers without touching business logic.
  - Strict adherence to the Inversion of Control principle.
"""

from abc import ABC, abstractmethod
from typing import Optional

from schemas import GenerationResult, OmniTaskRequest, ValidatedIntent
from core.schemas import OracleExtractData




# ──────────────────────────────────────────────
# Camera 1 Dependency: Billing
# ──────────────────────────────────────────────

class IBillingClient(ABC):
    """Contract for the billing/payment gateway (e.g., Stripe).

    Camera 1 (The Bouncer) uses this interface to verify that a tenant
    has sufficient credits BEFORE any expensive LLM calls are made.
    After successful generation, credits are charged via ``charge_credits``.
    """

    @abstractmethod
    async def check_balance(self, user_id: str) -> bool:
        """Check whether the user has remaining generation credits.

        Args:
            user_id: Tenant user identifier from ``RawPayload.user_id``.

        Returns:
            ``True`` if the user can afford at least one generation cycle.
        """
        pass

    @abstractmethod
    async def charge_credits(self, user_id: str, tokens_used: int) -> bool:
        """Deduct credits after a successful generation.

        Args:
            user_id: Tenant user identifier.
            tokens_used: Number of LLM tokens consumed (from ``GenerationResult``).

        Returns:
            ``True`` if the charge was applied successfully.
        """
        pass


# ──────────────────────────────────────────────
# Stateless Execution Dependency: Database
# ──────────────────────────────────────────────

class IDatabaseClient(ABC):
    """Contract for the persistence layer (e.g., Supabase / PostgreSQL).

    Used by Camera 1 for cache lookups (Stateless Execution) and by the
    Orchestrator to persist every generation result to the Canonical Ledger.
    """

    @abstractmethod
    async def get_cached_task(self, input_hash: str) -> Optional[GenerationResult]:
        """Look up a previously completed task by its input hash.

        Args:
            input_hash: SHA-256 hash produced by Camera 1 (The Bouncer).

        Returns:
            Cached ``GenerationResult`` if found, otherwise ``None``.
        """

    @abstractmethod
    async def save_task(self, result: GenerationResult) -> None:
        """Persist a generation result (success or failure) to the database.

        Args:
            result: Fully populated ``GenerationResult`` to store.
        """
        pass

    @abstractmethod
    async def search_relevant_nodes(self, query_vector: list[float], threshold: float = 0.25, limit: int = 3) -> list[dict]:
        """Perform a vector search (pgvector) for relevant UI/UX documentation.

        Args:
            query_vector: Embedding vector of the user's complaint.
            threshold: Cosine distance threshold (max allowed distance).
            limit: Maximum number of fragments to return.

        Returns:
            List of relevant document fragments (content + metadata).
        """
        pass


# ──────────────────────────────────────────────
# AI Layer Dependency: LLM Provider
# ──────────────────────────────────────────────

class IAIClient(ABC):
    """Contract for the LLM provider (e.g., Gemini 3.1 Flash).

    Encapsulates all AI interactions behind a stable interface so the
    pipeline is never coupled to a specific vendor SDK.

    - ``analyze_intent``  → powers Camera 2 (Intent Gatekeeper).
    - ``generate_bdui_patch`` → powers the Synthesis stage (Quantum Synthesis).
    """

    @abstractmethod
    async def fast_analyze(self, complaint: str) -> ValidatedIntent:
        """Classify a user complaint into an ``IntentType``.

        Camera 2 calls this to decide whether the complaint represents
        chronic UX friction (pass) or a non-actionable issue (reject).

        Args:
            complaint: Sanitized complaint text from ``RawPayload``.

        Returns:
            ``ValidatedIntent`` with the classification and confidence score.
        """

    @abstractmethod
    async def heavy_generate(self, task: OmniTaskRequest) -> GenerationResult:
        """Generate a cross-platform BDUI patch from the clean task capsule.

        This is the core Synthesis call (Grover's Algorithm pattern).
        The LLM receives ONLY the surgically extracted node and design
        tokens — never the full DOM.

        Args:
            task: ``OmniTaskRequest`` capsule assembled by Camera 4.

        Returns:
            ``GenerationResult`` containing the BDUI patch and token usage.
        """

    @abstractmethod
    async def generate_code_export(self, original_html: str, json_patch: dict) -> str:
        """Combine the original HTML with the JSON patch to generate a React/Tailwind component.
        
        Args:
            original_html: The extracted DOM snippet.
            json_patch: The generated BDUI JSON patch.
            
        Returns:
            A clean JSX string.
        """
        pass

    @abstractmethod
    async def embed_text(self, text: str) -> list[float]:
        """Generate a vector embedding for the given text.

        Args:
            text: Input string (complaint or doc fragment).

        Returns:
            List of floats representing the embedding vector.
        """
        pass

    @abstractmethod
    async def generate_content(self, prompt: str) -> str:
        """Low-level primitive: Generate raw text content from a prompt.
        
        This is used for custom orchestration where the structured OmniTask 
        pipeline (Camera 4) is bypassed (e.g., direct UI Surgery).

        Args:
            prompt: The full text prompt (including system instructions).
            
        Returns:
            The raw string response from the LLM.
        """
        pass


class ITranslationClient(ABC):
    """Contract for translation services (e.g., Google Cloud Translation API v3)."""

    @abstractmethod
    def detect_language(self, text: str) -> str:
        """Detect the language code of the input text.

        Args:
            text: The text to analyze.

        Returns:
            The language code (e.g., "ru", "kk", "en").
        """
        pass

    @abstractmethod
    def translate_text(self, text: str, target_lang: str) -> str:
        """Translate the input text to the target language.

        Args:
            text: The text to translate.
            target_lang: The target language code.

        Returns:
            The translated text.
        """
        pass


class IPageFetcher(ABC):
    """Contract for fetching rendered HTML via a real browser."""

    @abstractmethod
    async def fetch_page(self, url: str, wait_sec: float = 6.0) -> str:
        """Navigate to URL, wait for JS rendering, return full DOM HTML.

        Returns:
            Full page HTML string, or empty string on failure.
        """
        pass


class IProductExtractor(ABC):
    """Contract for extracting structured product data from raw HTML."""

    @abstractmethod
    async def extract_product(self, html: str, config: 'SiteConfig') -> Optional[OracleExtractData]:
        """Extract product data from a single product page HTML.

        Returns:
            OracleExtractData if extraction succeeds, None otherwise.
        """
        pass


class ICacheLayer(ABC):
    """Contract for the cache (Redis or fallback)."""

    @abstractmethod
    async def get(self, key: str) -> Optional[str]:
        pass

    @abstractmethod
    async def set(self, key: str, value: str, ttl: int = 300) -> None:
        pass


