from abc import ABC, abstractmethod
from typing import Optional

class IDOMParser(ABC):
    """
    Dependency Injection Interface for parsing HTML and extracting DOM nodes.
    This allows us to swap BeautifulSoup4, lxml, or a headless browser
    without modifying the core business logic of Camera 3.
    """
    
    @abstractmethod
    async def extract_node_by_id(self, html: str, node_id: str, depth: int) -> Optional[str]:
        """
        Extracts a specific node by its ID along with its surrounding context depth.
        Returns the HTML string of the extracted fragment, or None if the node is not found.
        """
        pass
