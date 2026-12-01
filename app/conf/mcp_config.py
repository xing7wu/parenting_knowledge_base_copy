from dataclasses import dataclass
import os
from dotenv import load_dotenv

load_dotenv()


@dataclass
class McpConfig:
    base_url: str
    api_key: str


mcp_config = McpConfig(
    base_url=os.getenv("MCP_BASE_URL"),
    api_key=os.getenv("MCP_API_KEY")
)
