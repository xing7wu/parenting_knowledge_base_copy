from dataclasses import dataclass
import os
from dotenv import load_dotenv

load_dotenv()


@dataclass
class LLMConfig:
    base_url: str
    api_key: str
    vl_model: str
    l_model: str
    temperature: float


lm_config = LLMConfig(
    base_url=os.getenv("LLM_BASE_URL"),
    api_key=os.getenv("LLM_API_KEY"),
    vl_model=os.getenv("VL_MODEL"),
    l_model=os.getenv("L_MODEL"),
    temperature=float(os.getenv("TEMPERATURE"))
)
