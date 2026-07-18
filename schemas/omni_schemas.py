"""
ForceShift v2.0 — Master Pydantic Contracts (Omni-Prism Pipeline).

All data exchange between Cameras, Agents, and the Orchestrator
MUST use these contracts. Raw dicts and JSON strings are PROHIBITED.
"""

from pydantic import BaseModel, ConfigDict, HttpUrl, Field, field_validator
from typing import Optional, Dict, Any
import math
from enum import Enum


# ──────────────────────────────────────────────
# 1. Enums (Classification Layer)
# ──────────────────────────────────────────────

class IntentType(str, Enum):
    """Classification of user complaint intent by Camera 2."""
    BUSINESS_COMPLAINT = "business_complaint"   # Жалобы на доставку/цены (Отбрасываем)
    CRITICAL_CRASH = "critical_crash"           # Ошибка 500, упал сервер (Отбрасываем)
    CHRONIC_FRICTION = "chronic_friction"       # Золотая жила: неудобный UX, плохой дизайн
    CHECKOUT = "checkout"                       # Omni-Checkout interception

class TaskStatus(str, Enum):
    """Lifecycle status of a generation task in the pipeline."""
    PENDING = "pending"
    CACHED = "cached"
    COMPLETED = "completed"
    FAILED = "failed"
    TOXIC = "toxic"  # v3.0: UI Circuit Breaker triggered (rage-click rollback)

class PatchStatus(str, Enum):
    """Lifecycle status of a generated UI patch (Human-in-the-Loop State Machine)."""
    ACTIVE = "active"
    BROKEN = "broken"
    PENDING_APPROVAL = "pending_approval"
    ARCHIVED = "archived"


# ──────────────────────────────────────────────
# 2. Incoming Contracts (Frontend / Parser -> Camera 1)
# ──────────────────────────────────────────────

class RawPayload(BaseModel):
    """
    Raw user request entering Camera 1 (The Bouncer).
    This is the 'chaos of the internet' before sanitization.
    """
    model_config = ConfigDict(strict=True)

    url: HttpUrl = Field(
        ...,
        description="URL of the problematic page."
    )
    user_complaint: str = Field(
        ...,
        min_length=5,
        max_length=1000,
        description="User complaint text or voice transcription (capped at 1000 chars)."
    )
    user_prompt: Optional[str] = Field(
        default=None,
        description="Optional manual override instructions for AI."
    )
    raw_dom: str = Field(
        ...,
        max_length=1_048_576,  # 1MB hard limit for security
        description="Raw HTML of the page (up to 1MB)."
    )
    target_url: Optional[str] = Field(
        default=None,
        description="URL of the problematic page (telemetry)."
    )
    original_html_snippet: Optional[str] = Field(
        default=None,
        description="Captured HTML snippet of the selected element to be modified."
    )
    user_id: str = Field(
        ...,
        min_length=1,
        description="User ID for billing and rate-limiting."
    )
    workspace_id: str = Field(
        default="personal",
        min_length=1,
        max_length=100,
        description="B2B workspace identifier. Defaults to 'personal' for solo users."
    )
    orbit_radius: int = Field(
        default=100,
        description="Pixi.js D3 Orbit (0=Core, 100=Visual, 200=Architect)."
    )
    physics_x: float = Field(
        default=0.0,
        description="D3-Force X-coordinate for rendering."
    )
    physics_y: float = Field(
        default=0.0,
        description="D3-Force Y-coordinate for rendering."
    )
    gravity_well_id: Optional[str] = Field(
        default=None,
        description="UUID of the parent UI core node singularity."
    )
    rage_clicks: int = Field(
        default=0,
        description="Number of times the user raged-clicked before reporting."
    )

    @field_validator("physics_x", "physics_y", mode="before")
    @classmethod
    def recover_broken_physics(cls, v: Any) -> float:
        if isinstance(v, (float, int)) and (math.isnan(v) or math.isinf(v)):
            return 0.0
        try:
            val = float(v)
            if math.isnan(val) or math.isinf(val):
                return 0.0
            return val
        except (ValueError, TypeError):
            return 0.0


# ──────────────────────────────────────────────
# 3. Internal Prism Contracts (Camera outputs)
# ──────────────────────────────────────────────

class ValidatedIntent(BaseModel):
    """
    Output of Camera 2 (Intent Gatekeeper).
    Only CHRONIC_FRICTION passes through to Camera 3.
    """
    model_config = ConfigDict(strict=True)

    intent_type: IntentType
    is_valid_for_generation: bool = Field(
        ...,
        description="True only if intent_type == CHRONIC_FRICTION."
    )
    confidence_score: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Model confidence in the classification (0.0 to 1.0)."
    )


class SurgicalExtractionNode(BaseModel):
    """
    Output of Camera 3 (Mathematical Extractor v3.0).
    Contains the isolated DOM fragment AND the mathematical BoxModelTree.
    """
    model_config = ConfigDict(strict=True)

    node_id: str = Field(..., description="Unique anchor of the friction node.")
    clean_html_snippet: str = Field(default="", description="Sterile HTML fragment.")
    context_tags: list[str] = Field(default_factory=list)
    math_context: Optional[str] = None


class OmniTaskRequest(BaseModel):
    """
    The perfectly clean data capsule sent to Gemini 3.1 Flash.
    """
    model_config = ConfigDict(strict=True)
    input_hash: str
    extracted_node: SurgicalExtractionNode
    complaint: str
    user_prompt: Optional[str] = None
    design_context: Optional[Dict[str, Any]] = None
    orbit_radius: int = 100


class GenerationResult(BaseModel):
    task_id: str
    status: TaskStatus
    input_hash: Optional[str] = None
    target_url: Optional[str] = None
    user_id: Optional[str] = None
    workspace_id: Optional[str] = "personal"
    bdui_json_patch: Optional[dict] = None
    patch_signature: Optional[str] = None
    patch_content_hash: Optional[str] = None
    tokens_used: Optional[int] = 0
    error_message: Optional[str] = None
    original_html_snippet: Optional[str] = None
    physics_x: float = 0.0
    physics_y: float = 0.0
    orbit_radius: int = 100
    gravity_well_id: Optional[str] = None
    frustration_score: int = 0



# ──────────────────────────────────────────────
# 6. Galaxy Radar & Scout Telemetry (Holographic Bridge)
# ──────────────────────────────────────────────

class GalaxyNodeData(BaseModel):
    """
    Contract for a single node in the GPU-Accelerated Galaxy Graph.
    Used by Pixi.js / D3-Force via the /galaxy/radar endpoint.
    """
    id: str = Field(..., description="Unique node ID (UUID).")
    physics_x: float = Field(default=0.0)
    physics_y: float = Field(default=0.0)
    orbit_radius: int = Field(default=100)
    drift_score: float = Field(default=0.0, description="Cosine distance drift 1 - (Vold <=> Vnew).")
    has_drift_pulse: bool = Field(default=False, description="True if drift > threshold (0.15).")
    intent_hypothesis: Optional[str] = Field(None, description="Gemini-generated business intent theory.")
    design_tokens: Optional[Dict[str, str]] = Field(None, description="Extracted Design DNA.")

class GalaxyRadarResponse(BaseModel):
    """
    Payload containing the entire live constellation state.
    """
    nodes: list[GalaxyNodeData] = Field(default_factory=list)

