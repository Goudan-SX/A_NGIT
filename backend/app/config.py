"""Guardian-AI 后端配置。

所有配置均可通过环境变量或项目根目录 .env 覆盖。
"""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent          # backend/
ROOT_DIR = BASE_DIR.parent                                 # 仓库根目录
FRONTEND_DIR = ROOT_DIR / "HTML+CSS"
DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
THUMB_DIR = DATA_DIR / "thumbnails"


def load_dotenv() -> None:
    """极简 .env 读取，避免为了一个配置引入额外依赖。"""
    env_path = ROOT_DIR / ".env"
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


load_dotenv()

APP_NAME = "Guardian-AI API"
APP_VERSION = "2.0.0"
HOST = os.getenv("APP_HOST", "127.0.0.1")
PORT = int(os.getenv("APP_PORT", "8000"))

# --------------------------------------------------------------------------
# SQL Server（默认使用本机 LocalDB，可通过 .env 切换到正式 SQL Server）
# --------------------------------------------------------------------------
DB_DRIVER = os.getenv("DB_DRIVER", "ODBC Driver 17 for SQL Server")
DB_SERVER = os.getenv("DB_SERVER", r"(localdb)\MSSQLLocalDB")
DB_NAME = os.getenv("DB_NAME", "AntiFraudGuard")
DB_USER = os.getenv("DB_USER", "")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_TRUSTED = os.getenv("DB_TRUSTED", "yes").lower() in {"1", "yes", "true", "on"}
DB_ENCRYPT = os.getenv("DB_ENCRYPT", "no")
DB_TIMEOUT = int(os.getenv("DB_TIMEOUT", "10"))

# 新装数据库文件默认放在项目 database/mssql，便于整目录迁移
DB_DATA_DIR = ROOT_DIR / "database" / "mssql"
DB_DATA_DIR.mkdir(parents=True, exist_ok=True)

# 用户中心独立数据库（共享表 + user_id 租户标识列）
USER_DB_NAME = os.getenv("USER_DB_NAME", "user")
# root 管理员初始密码；安装脚本会写入随机值，已有数据库不受影响
ROOT_PASSWORD = os.getenv("ROOT_PASSWORD", "").strip() or "zhf123...aA"
# 普通用户名额（root 不占名额）
MAX_USERS = int(os.getenv("MAX_USERS", "7"))
# 每用户存储上限（GB）
USER_STORAGE_GB = int(os.getenv("USER_STORAGE_GB", "1"))

# 时效性数据保留策略
STAGING_TTL_DAYS = int(os.getenv("STAGING_TTL_DAYS", "7"))
SOFT_DELETE_RETENTION_DAYS = int(os.getenv("SOFT_DELETE_RETENTION_DAYS", "30"))

# --------------------------------------------------------------------------
# DeepSeek V4.1 Flash（默认优先的文本 + 视觉模型）
# 官方模型名 deepseek-flash，原生支持 text + image 输入。
# --------------------------------------------------------------------------
_deepseek_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
if _deepseek_key and not _deepseek_key.startswith("sk-") and len(_deepseek_key) == 32:
    _deepseek_key = "sk-" + _deepseek_key
DEEPSEEK_API_KEY = _deepseek_key
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-flash")
DEEPSEEK_VISION_MODEL = os.getenv("DEEPSEEK_VISION_MODEL", "deepseek-flash")
DEEPSEEK_TIMEOUT = int(os.getenv("DEEPSEEK_TIMEOUT", "90"))
FAST_TEXT_MODEL = os.getenv("FAST_TEXT_MODEL", "Qwen/Qwen2.5-7B-Instruct").strip()
FAST_TEXT_MAX_CHARS = int(os.getenv("FAST_TEXT_MAX_CHARS", "2000"))

# --------------------------------------------------------------------------
# 本地安全与机器身份
# --------------------------------------------------------------------------
# 本地 API 令牌：优先环境变量；否则写入 backend/data/.local_api_token
LOCAL_API_TOKEN = os.getenv("LOCAL_API_TOKEN", "").strip()
# 允许调用外部大模型的机器指纹；为空时外部模型默认关闭，改用基础库/本地规则
AUTHORIZED_MACHINE_ID = os.getenv("AUTHORIZED_MACHINE_ID", "").strip()
# 外部 AI 总开关（仍受机器指纹与请求来源限制）
EXTERNAL_AI_ALLOWED = os.getenv("EXTERNAL_AI_ALLOWED", "yes").lower() in {"1", "yes", "true", "on"}
DEEPSEEK_ENABLED = bool(DEEPSEEK_API_KEY)

# --------------------------------------------------------------------------
# Qwen / 通义千问（语音 ASR 与备用多模态能力）
# 未配置 Key 时自动跳过，不影响本地规则与 DeepSeek。
# --------------------------------------------------------------------------
QWEN_API_KEY = os.getenv("QWEN_API_KEY", "").strip()
QWEN_BASE_URL = os.getenv("QWEN_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1").rstrip("/")
QWEN_TEXT_MODEL = os.getenv("QWEN_TEXT_MODEL", "qwen-plus")
QWEN_VL_MODEL = os.getenv("QWEN_VL_MODEL", "qwen-vl-max")
QWEN_AUDIO_MODEL = os.getenv("QWEN_AUDIO_MODEL", "qwen3-asr-flash")
QWEN_TIMEOUT = int(os.getenv("QWEN_TIMEOUT", "60"))
QWEN_ENABLED = bool(QWEN_API_KEY)

# --------------------------------------------------------------------------
# SiliconFlow 语音识别与后处理（独立 Key，不影响文本/视觉）
# --------------------------------------------------------------------------
ASR_API_KEY = os.getenv("SILICONFLOW_ASR_API_KEY", "").strip()
ASR_BASE_URL = os.getenv("SILICONFLOW_ASR_BASE_URL", "https://api.siliconflow.cn/v1").rstrip("/")
ASR_MODEL = os.getenv("SILICONFLOW_ASR_MODEL", "XingChenAGI/XingChenASR-V3.2")
ASR_TIMEOUT = int(os.getenv("SILICONFLOW_ASR_TIMEOUT", "120"))
POSTPROCESS_API_KEY = os.getenv("SILICONFLOW_POST_API_KEY", "").strip()
POSTPROCESS_BASE_URL = os.getenv("SILICONFLOW_POST_BASE_URL", "https://api.siliconflow.cn/v1").rstrip("/")
POSTPROCESS_MODEL = os.getenv("SILICONFLOW_POST_MODEL", "THUDM/GLM-Z1-9B-0414")
POSTPROCESS_TIMEOUT = int(os.getenv("SILICONFLOW_POST_TIMEOUT", "60"))
ASR_ENABLED = bool(ASR_API_KEY)

# 额外处理模型（GLM-Z1，文本推理/链条挖掘/证据复核，不用于实时视觉）
AUX_API_KEY = os.getenv("SILICONFLOW_AUX_API_KEY", "").strip()
AUX_BASE_URL = os.getenv("SILICONFLOW_AUX_BASE_URL", "https://api.siliconflow.cn/v1").rstrip("/")
AUX_MODEL = os.getenv("SILICONFLOW_AUX_MODEL", "THUDM/GLM-Z1-9B-0414")
AUX_TIMEOUT = int(os.getenv("SILICONFLOW_AUX_TIMEOUT", "90"))
AUX_ENABLED = bool(AUX_API_KEY)

# 分担模型（后台/低优先级任务，独立 Key）
SHARE_API_KEY = os.getenv("SILICONFLOW_SHARE_API_KEY", "").strip()
SHARE_BASE_URL = os.getenv("SILICONFLOW_SHARE_BASE_URL", "https://api.siliconflow.cn/v1").rstrip("/")
SHARE_MODEL = os.getenv("SILICONFLOW_SHARE_MODEL", "Qwen/Qwen3-8B")
SHARE_TIMEOUT = int(os.getenv("SILICONFLOW_SHARE_TIMEOUT", "180"))
SHARE_ENABLED = bool(SHARE_API_KEY)

# --------------------------------------------------------------------------
# 上传限制
# --------------------------------------------------------------------------
MAX_IMAGE_MB = int(os.getenv("MAX_IMAGE_MB", "10"))
MAX_AUDIO_MB = int(os.getenv("MAX_AUDIO_MB", "25"))
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".webm", ".flac", ".amr"}

for folder in (DATA_DIR, UPLOAD_DIR, THUMB_DIR):
    folder.mkdir(parents=True, exist_ok=True)