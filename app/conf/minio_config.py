from dataclasses import dataclass
import os
from dotenv import load_dotenv

load_dotenv()


@dataclass
class MinIOConfig:
    endpoint: str  # MinIO服务地址（含http/https和端口）
    access_key: str  # 账号
    secret_key: str  # 密码
    bucket_name: str  # MinIO默认存储桶名
    img_dir: str  # Minio存储图片的文件夹
    secure: bool  # 是否启用HTTPS（True/False）


# 实例化MinIO配置对象，自动从.env读取配置并绑定
minio_config = MinIOConfig(
    endpoint=os.getenv("MINIO_ENDPOINT"),
    access_key=os.getenv("MINIO_ACCESS_KEY"),
    secret_key=os.getenv("MINIO_SECRET_KEY"),
    bucket_name=os.getenv("MINIO_BUCKET_NAME"),
    img_dir=os.getenv("MINIO_IMG_DIR"),
    secure=os.getenv("MINIO_SECURE") == "True"
)
