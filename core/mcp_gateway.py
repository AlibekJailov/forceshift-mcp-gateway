import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import hashlib
import json
import logging
from mcp.server.fastmcp import FastMCP

from core.cache_manager import redis_client
from core.niche_forge import NicheForge
from core.vaccine_injector import VaccineInjector
from core.adapters.opal_adapter import OpalRegistry
from core.telemetry_cortex import get_cortex

logger = logging.getLogger("forceshift.mcp_gateway")

# Supabase admin — optional, may be None in B2D/read-only mode
try:
    from core.billing import supabase_admin  # noqa: F401
except Exception:
    supabase_admin = None

# Initialize B2A FastMCP application instance
mcp_app = FastMCP("ForceShift-B2A")


# ── Dynamic Tool Registration for Opal Workflows ─────────────────────

def _register_dynamic_opal_tool(name: str, description: str, parameters: dict) -> None:
    """Helper to dynamically add tools to FastMCP using dynamic signatures."""
    # Define a dynamic function to be used as tool callback.
    # FastMCP list_tools inspects parameter type hints. We construct a Pydantic model for validation.
    from pydantic import create_model, Field
    from typing import Optional
    
    props = parameters.get("properties", {})
    required = parameters.get("required", [])
    
    fields = {}
    for key, prop in props.items():
        p_type = str
        if prop.get("type") == "integer":
            p_type = int
        elif prop.get("type") == "boolean":
            p_type = bool
            
        desc = prop.get("description", "")
        if key in required:
            fields[key] = (p_type, Field(..., description=desc))
        else:
            fields[key] = (Optional[p_type], Field(None, description=desc))
            
    InputModel = create_model(f"{name}_Input", **fields)
    
    # We define the function signature using FastMCP guidelines
    async def dynamic_tool(**kwargs) -> str:
        # Validate kwargs
        validated = InputModel(**kwargs)
        logger.info(f"🔌 [MCP-B2A] Dynamic Opal tool '{name}' executed with parameters: {validated.model_dump()}")
        return json.dumps({
            "status": "success",
            "workflow": name,
            "inputs": validated.model_dump()
        })
        
    dynamic_tool.__name__ = name
    dynamic_tool.__doc__ = description
    
    # We dynamically construct the signature so FastMCP's inspect can read parameter names
    import inspect
    sig_params = []
    for key, (p_type, field_meta) in fields.items():
        sig_params.append(
            inspect.Parameter(
                key,
                inspect.Parameter.KEYWORD_ONLY,
                default=inspect.Parameter.empty if key in required else None,
                annotation=p_type
            )
        )
    dynamic_tool.__signature__ = inspect.Signature(sig_params)
    
    # Register directly via FastMCP's internal tool registry decorator
    mcp_app.tool(name=name, description=description)(dynamic_tool)


# Subscribe mcp_gateway to OpalRegistry notifications for real-time and startup workflow load
OpalRegistry.add_on_register_callback(_register_dynamic_opal_tool)
from typing import Optional



@mcp_app.tool(
    name="get_premium_ui_block",
    description=(
        "Retrieve the premium ForceShift overlay layout (Shadow DOM HTML & styling tokens) "
        "for a given domain. If the layout is not cached, automatically triggers a lazy "
        "generation cycle via the NicheForge DAG."
    ),
)
async def get_premium_ui_block(domain: str) -> str:
    """
    MCP tool to resolve VisualDNAPacket by domain.
    Queries Redis first (Cache Hit). On miss, launches NicheForge lazy generation.
    
    Args:
        domain: Target domain (e.g., 'dhl.com', 'booking.com').
        
    Returns:
        JSON serialized string containing the packet details and layout.
    """
    logger.info(f"🔌 [MCP-B2A] Request received for domain: {domain}")
    
    url_hash = hashlib.md5(domain.encode("utf-8")).hexdigest()
    
    cached_data = None
    if redis_client:
        try:
            # Check both possible Redis key formats for maximum resilience
            cached_data = await redis_client.get(f"fs:forceshift:skeleton:{url_hash}")
            if not cached_data:
                cached_data = await redis_client.get(f"fs:visual_dna:{url_hash}")
        except Exception as e:
            logger.warning(f"⚠️ [MCP-B2A] Redis lookup error: {e}")

    # Case A: Cache Hit
    if cached_data:
        logger.info(f"🎯 [MCP-B2A] Cache HIT for domain: {domain}")
        if isinstance(cached_data, bytes):
            cached_data = cached_data.decode("utf-8")
            
        packet_dict = json.loads(cached_data)
        packet_dict["source"] = "cache"
        # Crystallize premium_kit if not already present
        if "premium_kit" not in packet_dict:
            try:
                registry = VaccineInjector.VACCINE_REGISTRY
                default_slug = next(iter(registry))
                sig = registry[default_slug]().physics_signature()
                packet_dict["premium_kit"] = {
                    "vaccine_type": default_slug,
                    "kinetics": {"model": sig.get("model")},
                    "rendering_engine": sig.get("css_engine", "WebGPU/WASM"),
                    "schema_version": sig.get("schema_version", "22.0"),
                }
            except Exception:
                pass
        return json.dumps(packet_dict, ensure_ascii=False)

    # Case B: Cache Miss -> Lazy NicheForge DAG generation
    logger.warning(f"🔍 [MCP-B2A] Cache MISS for domain: {domain}. Initializing Lazy Forge...")
    
    forge = NicheForge()
    generated_dict = await forge.generate_niche_ui(niche_key=domain, domain_context={"domain": domain})
    
    # Ensure source is annotated
    generated_dict["source"] = "lazy_forge"
    
    # Crystallize premium_kit from NicheForge output or generate fallback
    if "premium_kit" not in generated_dict:
        try:
            registry = VaccineInjector.VACCINE_REGISTRY
            default_slug = next(iter(registry))
            sig = registry[default_slug]().physics_signature()
            generated_dict["premium_kit"] = {
                "vaccine_type": default_slug,
                "kinetics": {"model": sig.get("model")},
                "rendering_engine": sig.get("css_engine", "WebGPU/WASM"),
                "schema_version": sig.get("schema_version", "22.0"),
            }
        except Exception:
            pass
    
    logger.info(f"⚡ [MCP-B2A] Lazy generation success for domain: {domain}")
    return json.dumps(generated_dict, ensure_ascii=False)


# ── New V21.0 Tools ───────────────────────────────────────────────────────────

@mcp_app.tool(
    name="get_ux_metrics",
    description=(
        "Read-only probe into ForceShift TelemetryCortex. Returns performance score, "
        "frustration index, signal quality, and a human-readable summary for a given "
        "niche key. Zero cost for B2D (agent-to-agent) traffic — no DJ tokens deducted."
    ),
)
async def get_ux_metrics(niche_key: str) -> str:
    """
    MCP tool to retrieve live UX telemetry metrics for a niche.
    Read-only: never mutates TelemetryCortex state.

    Args:
        niche_key: Niche identifier (e.g., 'ecommerce:fashion', 'fintech:payments').

    Returns:
        JSON string with fields: niche_key, performance_score, frustration_index,
        signal_quality, summary.
    """
    logger.info(f"📊 [MCP-B2A] get_ux_metrics called for niche: {niche_key}")

    cortex = get_cortex()
    score = cortex.get_performance_score(niche_key)
    mu, sigma = cortex.get_frustration_stats(niche_key)

    # Determine signal quality label based on sample size
    entry = cortex._registry.get_or_create(niche_key)
    n = entry.get("n", 0)
    if n < 5:
        signal_quality = "low"
    elif n < 20:
        signal_quality = "medium"
    else:
        signal_quality = "high"

    conversion_delta = round(score - 50.0, 2)
    frustration_pct = round(mu * 100.0, 1)

    direction = "above" if conversion_delta >= 0 else "below"
    summary = (
        f"Niche '{niche_key}' is performing {abs(conversion_delta):.1f}% {direction} baseline "
        f"(score={score:.1f}/100). Frustration index: {frustration_pct:.1f}%. "
        f"Signal quality: {signal_quality} (n={n} events)."
    )

    payload = {
        "niche_key": niche_key,
        "performance_score": round(score, 2),
        "frustration_index": round(mu, 4),
        "frustration_sigma": round(sigma, 4),
        "signal_quality": signal_quality,
        "sample_size": n,
        "conversion_delta_pct": conversion_delta,
        "summary": summary,
    }

    logger.info(f"✅ [MCP-B2A] get_ux_metrics → score={score:.1f}, n={n}, quality={signal_quality}")
    return json.dumps(payload, ensure_ascii=False)


@mcp_app.tool(
    name="track_price_anomaly",
    description=(
        "Subscribe to conversion anomaly alerts for a domain. When ForceShift detects "
        "a conversion drop exceeding threshold_pct over a 20-event window, an alert is "
        "queued for delivery. This is a registration stub — full AWaaS webhook delivery "
        "is handled by core/webhook_dispatcher.py."
    ),
)
async def track_price_anomaly(domain: str, threshold_pct: float = 15.0) -> str:
    """
    MCP tool to register interest in anomaly alerts for a domain.
    Phase 1 stub: returns a subscription confirmation without DB writes.
    Full persistence and delivery is implemented in AWaaS (Phase 2).

    Args:
        domain: Target domain to watch (e.g., 'amazon.com').
        threshold_pct: Alert trigger threshold in percent (default 15.0%).

    Returns:
        JSON string with subscription status and metadata.
    """
    logger.info(f"🔔 [MCP-B2A] track_price_anomaly stub → domain={domain}, threshold={threshold_pct}%")

    # Phase 1: stub — no DB writes, no DJ cost
    payload = {
        "status": "subscribed",
        "domain": domain,
        "threshold_pct": threshold_pct,
        "delivery_mode": "pull",  # Phase 2 will upgrade to push/webhook
        "note": "AWaaS push delivery activates in V21.0 Phase 2. Use GET /api/v1/anomalies for pull.",
    }
    return json.dumps(payload, ensure_ascii=False)


# ─────────────────────────────────────────────────────────────────────────────
# v22.0 — Product Extraction Tool for B2A Agents
# ─────────────────────────────────────────────────────────────────────────────

from core.oracle_service import OracleService

class MCPRedisCacheWrapper:
    async def get(self, key: str):
        if redis_client:
            try:
                val = await redis_client.get(key)
                if val:
                    if isinstance(val, bytes):
                        return val.decode("utf-8")
                    return val
            except Exception:
                pass
        return None

    async def set(self, key: str, value: str, ttl: int = 300):
        if redis_client:
            try:
                await redis_client.setex(key, ttl, value)
            except Exception:
                pass

mcp_oracle_service = OracleService(
    cache=MCPRedisCacheWrapper(),
    redis_client=redis_client
)

@mcp_app.tool(
    name="extract_product_details",
    description=(
        "Extract structured details (title, price, image URL, availability) from any product page URL. "
        "Supports major marketplaces like Kaspi.kz. Uses cached data if available."
    ),
)
async def extract_product_details(url: str) -> str:
    """
    MCP tool to extract product details from a single product page URL.
    
    Args:
        url: The absolute product detail URL (e.g. 'https://kaspi.kz/shop/p/...').
        
    Returns:
        JSON string containing status, source, latency_ms and product data.
    """
    logger.info(f"🔌 [MCP-B2A] extract_product_details called for URL: {url}")
    try:
        res = await mcp_oracle_service.extract(url)
        return json.dumps(res, ensure_ascii=False)
    except Exception as e:
        logger.error(f"❌ [MCP-B2A] Extraction failed for {url}: {e}")
        return json.dumps({
            "status": "failure",
            "message": str(e)
        }, ensure_ascii=False)


if __name__ == "__main__":
    mcp_app.run()


