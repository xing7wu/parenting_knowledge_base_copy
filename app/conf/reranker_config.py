from dataclasses import dataclass
import os
from dotenv import load_dotenv

load_dotenv()


@dataclass
class RerankerConfig:
    reranker_model_path: str  # 本地模型路径
    reranker_model_device: str  # 运行设备(cuda:0/cpu)
    reranker_model_float16: bool  # 是否开启半精度（1=True/0=False）


reranker_config = RerankerConfig(
    reranker_model_path=os.getenv("BGE_RERANKER_PATH"),
    reranker_model_device=os.getenv("BGE_RERANKER_DEVICE"),
    # 特殊处理：将.env中的1/0转为布尔值，兼容常见的数字/字符串格式
    reranker_model_float16=os.getenv("BGE_RERANKER_FLOAT16") in ("1", "True", "true", 1)
)
