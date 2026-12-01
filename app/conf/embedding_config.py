from dataclasses import dataclass
import os
from dotenv import load_dotenv

load_dotenv()


@dataclass
class EmbeddingConfig:
    embedding_model_path: str  # 本地模型路径
    embedding_model_name: str  # 模型仓库标识
    embedding_model_device: str  # 运行设备(cuda:0/cpu)
    embedding_model_float16: bool  # 是否开启半精度（1=True/0=False）


embedding_config = EmbeddingConfig(
    embedding_model_path=os.getenv("BGE_M3_PATH"),
    embedding_model_name=os.getenv("BGE_M3_NAME"),
    embedding_model_device=os.getenv("BGE_M3_DEVICE"),
    # 特殊处理：将.env中的1/0转为布尔值，兼容常见的数字/字符串格式
    embedding_model_float16=os.getenv("BGE_M3_FLOAT16") in ("1", "True", "true", 1)
)
