import os
import yaml
from typing import Any, Dict, Optional
import logging

from pydantic import BaseModel

logger = logging.getLogger(__name__)


class PromptKeyRef(BaseModel):
    key: str


class PromptProfilesConfig(BaseModel):
    common: Dict[str, PromptKeyRef] = {}
    overrides: Dict[str, Dict[str, PromptKeyRef]] = {}


class PromptProfilesRoot(BaseModel):
    profiles: PromptProfilesConfig


class PromptRegistry:
    """Load prompt profile registry and resolve prompt keys by task/content type."""

    def __init__(self, profiles_path: Optional[str] = None):
        base_dir = os.path.dirname(os.path.abspath(__file__))
        self.profiles_path = profiles_path or os.path.join(base_dir, "profiles.yaml")
        self._profiles: PromptProfilesConfig = PromptProfilesConfig()
        self._load_profiles()

    def _load_profiles(self) -> None:
        if not os.path.exists(self.profiles_path):
            logger.warning(f"Prompt profiles not found: {self.profiles_path}")
            self._profiles = PromptProfilesConfig()
            return
        try:
            with open(self.profiles_path, "r", encoding="utf-8") as f:
                raw: Any = yaml.safe_load(f) or {}
                data: Dict[str, Any] = raw if isinstance(raw, dict) else {}
                root = PromptProfilesRoot.model_validate(data)
                self._profiles = root.profiles
        except Exception as exc:
            logger.error(f"Failed to load prompt profiles: {exc}")
            self._profiles = PromptProfilesConfig()

    def reload(self) -> None:
        self._load_profiles()

    def _extract_key(self, value: Any) -> Optional[str]:
        if not value:
            return None
        if isinstance(value, PromptKeyRef):
            return value.key
        if isinstance(value, str):
            return value
        if isinstance(value, dict):
            key = value.get("key")
            return key if isinstance(key, str) else None
        return None

    def get_prompt_key(self, task_type: str, content_type: Optional[str], require_override: bool) -> Optional[str]:
        overrides = self._profiles.overrides
        common = self._profiles.common
        content_type = content_type or "generic"

        if require_override:
            override_block = overrides.get(content_type, {})
            key = self._extract_key(override_block.get(task_type))
            if key:
                return key
            fallback_block = overrides.get("generic", {})
            return self._extract_key(fallback_block.get(task_type))

        return self._extract_key(common.get(task_type))
