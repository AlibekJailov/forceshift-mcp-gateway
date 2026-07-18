from pydantic import BaseModel, Field
from typing import Dict, Any, Optional

class SurgicalExtractRequest(BaseModel):
    """
    Contract for data entering Camera 3 (Surgical Extractor).
    Only the requested Node ID, its context radius, and the full DOM are provided.
    """
    node_id: str = Field(
        ..., 
        description="The unique identifier of the DOM node suffering from 'chronic friction' (e.g., 'node-842')"
    )
    full_html: str = Field(
        ...,
        description="The raw HTML document from which the node should be extracted."
    )
    extract_depth: int = Field(
        default=2,
        description="How many layers of parent/child context to include around the target node."
    )

class ExtractedNode(BaseModel):
    """
    Contract for data exiting Camera 3.
    This is what gets wrapped in the Context Capsule and sent to the LLM.
    """
    node_id: str = Field(..., description="The ID of the extracted node.")
    extracted_html: str = Field(
        ..., 
        description="The surgically extracted HTML string for the target node and its specified depth context."
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Additional context, such as detected CSS classes, attributes, or text content."
    )
