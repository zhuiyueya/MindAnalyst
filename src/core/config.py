from dotenv import load_dotenv
from pydantic_settings import BaseSettings
from pydantic import Field
from typing import Optional

load_dotenv()


class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql+asyncpg://user:password@localhost:5432/mind_analyst"
    OPENAI_API_KEY: Optional[str] = None
    OPENAI_BASE_URL: Optional[str] = None
    OPENAI_MODEL: Optional[str] = None
    HF_ENDPOINT: Optional[str] = None
    EMBEDDING_MODEL_NAME: str = "paraphrase-multilingual-MiniLM-L12-v2" # or text-embedding-3-small
    EMBEDDING_PROVIDER: str = "sentence_transformer"
    EMBEDDING_DEVICE: Optional[str] = None
    EMBEDDING_NORMALIZE: bool = True
    EMBEDDING_BATCH_SIZE: int = 32
    EMBEDDING_MAX_CHARS: int = 8000
    SUMMARY_PROMPT_PROFILE: str = "video_summary/v1"
    MODEL_CONFIG_PATH: str = "src/models/provider_models.yaml"
    CATEGORY_BATCH_SIZE: int = 500

    MINIO_ENDPOINT: str = "localhost:9000"
    MINIO_ACCESS_KEY: str = "minioadmin"
    MINIO_SECRET_KEY: str = "minioadmin"
    MINIO_SECURE: bool = False
    MINIO_BUCKET_NAME: str = "mind-analyst-files"
    MINIO_PRESIGN_EXPIRES_S: int = 7 * 24 * 3600
    MINIO_AVATAR_PRESIGN_EXPIRES_S: int = 3600

    BILIBILI_PLAY_URL: str = "https://api.bilibili.com/x/player/playurl"
    BILIBILI_VIEW_URL: str = "https://api.bilibili.com/x/web-interface/view"
    BILIBILI_USER_AGENT: str = (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
    BILIBILI_AUTHOR_IMPORT_LIMIT: int = Field(default=2, ge=1, le=2147483647)
    BILIBILI_HTTP_TIMEOUT_S: int = 20
    BILIBILI_DOWNLOAD_DIR: str = "downloads"
    BILIBILI_BROWSER_HEADLESS: bool = False
    BILIBILI_BROWSER_SCROLL_TIMES: int = 3
    BILIBILI_BROWSER_SCROLL_SLEEP_S: float = 1.0

    ASR_PROVIDER: str = "openai_compatible"
    ASR_API_KEY: Optional[str] = None
    ASR_BASE_URL: Optional[str] = None
    ASR_MODEL: str = "FunAudioLLM/SenseVoiceSmall"
    ASR_TIMEOUT_S: int = 60
    ASR_FFMPEG_BIN: str = "ffmpeg"
    
    COLLECTION_UPLOAD_MB: int = 1024
    COLLECTION_WORKERS: int = Field(default=2, ge=1, le=4)
    COLLECTION_POLL_S: float = Field(default=1, ge=0.1, le=120)
    COLLECTION_ASR_WINDOW_S: int = Field(default=45, ge=1, le=1200)
    COLLECTION_SUBTITLE_GAP_S: int = 4
    COLLECTION_VISUAL_WINDOW_S: int = Field(default=180, ge=2, le=3600)
    COLLECTION_VISUAL_FPS: int = Field(default=4, ge=1, le=30)
    COLLECTION_VISUAL_WIDTH: int = Field(default=640, ge=128, le=1920)
    COLLECTION_MODEL_TIMEOUT_S: int = 150
    COLLECTION_REPORT_CHARS: int = 24000
    COLLECTION_AGENT_STEPS: int = Field(default=6, ge=1, le=16)
    COLLECTION_CLIP_SECONDS: int = 15
    COLLECTION_FFPROBE: str = "ffprobe"

    APP_ORIGINS: str = "http://127.0.0.1:5173,http://localhost:5173"
    LOGIN_SECRET: str | None = None
    SESSION_SECURE: bool = True
    PLAYBACK_TTL_S: int = Field(default=900, ge=60, le=3600)
    SESSION_TTL_S: int = Field(default=604800, ge=300)
    LOGIN_CODE_TTL_S: int = Field(default=600, ge=60, le=1800)
    SMTP_HOST: str | None = None
    SMTP_PORT: int = 587
    SMTP_STARTTLS: bool = True
    SMTP_USERNAME: str | None = None
    SMTP_PASSWORD: str | None = None
    SMTP_FROM: str = "Mind Analyst <login@localhost>"
    ADMIN_EMAIL: str | None = None
    ADMIN_TOTP_SECRET: str | None = None
    DAILY_SUPPORT_LIMIT: int = Field(default=5, ge=1)
    PLATFORM_DAILY_MODEL_CALLS: int = Field(default=2000, ge=1)
    DAILY_IMPORT_LIMIT: int = Field(default=30, ge=1)
    DAILY_CHAT_LIMIT: int = Field(default=100, ge=1)
    UPLOAD_SPOOL: str = ".upload-spool"
    UPLOAD_CHUNK_MB: int = Field(default=4, ge=1, le=16)
    UPLOAD_EXPIRY_S: int = Field(default=86400, ge=60)
    UPLOAD_OPEN_LIMIT: int = Field(default=5, ge=1)
    IMPORT_BATCH_MAX: int = Field(default=10, ge=1)
    PUBLIC_AUTHOR_MAX: int = Field(default=20, ge=1)
    MEDIA_PROCESS_TIMEOUT_S: int = Field(default=900, ge=1)
    VIDEO_MAX_SECONDS: int = Field(default=7200, ge=1)
    LOGIN_SENDS_PER_HOUR: int = Field(default=12, ge=1)
    LOGIN_ATTEMPTS: int = Field(default=5, ge=1)
    RUN_EMBEDDED_WORKER: bool = True

    class Config:
        env_file = ".env"
        extra = "ignore"

settings = Settings()
