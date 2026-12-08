import os
import yaml
import logging
from typing import Any, Dict, Literal, Optional, cast

from pydantic import BaseModel, Field
from src.core.config import settings

logger = logging.getLogger(__name__)


class ProviderConfig(BaseModel):
    base_url: str
    api_key_env: str
    base_url_env: Optional[str] = None


class ModelConfig(BaseModel):
    id: str
    provider: str
    model_name: str
    video_input: Literal["video_url", "frames", "none"] = "none"
    frame_count: int = Field(default=8, ge=2, le=24)
    concurrency: int = Field(default=1, ge=1, le=8)
    stream_text: bool = False
    window_seconds: Optional[int] = Field(default=None, ge=2, le=3600)
    price: float = 0


class ProviderModelsConfig(BaseModel):
    providers: Dict[str, ProviderConfig]
    models: list[ModelConfig]
    scenes: Dict[str, str]


class ModelProviderRegistry:
    def __init__(self, config_path: Optional[str] = None):
        self.config_path = config_path or settings.MODEL_CONFIG_PATH
        self.providers: Dict[str, ProviderConfig] = {}
        self.models: Dict[str, ModelConfig] = {}
        self.scenes: Dict[str, str] = {}
        self._load_config()

    def _resolve_path(self, path: str) -> str:
        if os.path.isabs(path):
            return path
        base_dir = os.path.dirname(os.path.abspath(__file__))
        project_root = os.path.abspath(os.path.join(base_dir, "..", ".."))
        return os.path.join(project_root, path)

    def _load_config(self) -> None:
        if not self.config_path:
            logger.warning("Model config path not set")
            return
        resolved = self._resolve_path(self.config_path)
        if not os.path.exists(resolved):
            logger.warning("Model config not found: %s", resolved)
            return
        try:
            with open(resolved, "r", encoding="utf-8") as f:
                raw: Any = yaml.safe_load(f) or {}
        except Exception as exc:
            logger.error("Failed to load model config: %s", exc)
            return

        data: Dict[str, Any] = cast(Dict[str, Any], raw) if isinstance(raw, dict) else {}
        try:
            config = ProviderModelsConfig.model_validate(data)
        except Exception as exc:
            logger.error("Invalid model config schema: %s", exc)
            self.providers = {}
            self.models = {}
            self.scenes = {}
            return

        self.providers = dict(config.providers)
        self.models = {m.id: m for m in config.models}
        self.scenes = dict(config.scenes)

    def get_scene_model_id(self, scene: str) -> Optional[str]:
        value = self.scenes.get(scene)
        return value if isinstance(value, str) else None

    def get_model_config(self, model_id: Optional[str]) -> Optional[ModelConfig]:
        if not model_id:
            return None
        return self.models.get(model_id)

    def get_provider_config(self, provider_name: Optional[str]) -> Optional[ProviderConfig]:
        if not provider_name:
            return None
        return self.providers.get(provider_name)

    def reload(self) -> None:
        self.providers = {}
        self.models = {}
        self.scenes = {}
        self._load_config()
