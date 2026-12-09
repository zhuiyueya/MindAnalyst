import asyncio
import time
from collections.abc import Awaitable, Callable
import base64
import logging
import json
import os
import re
from pathlib import Path
from typing import Literal, TypeVar
from openai import AsyncOpenAI
from pydantic import ValidationError

from src.core.config import settings
from src.adapters.media.collection_media import sample_frames
from src.domain.collections import DTO
from src.models.provider_registry import ModelProviderRegistry
from src.prompts.manager import PromptManager
from src.prompts.registry import PromptRegistry

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=DTO)


class Scene(DTO):
    model: str
    provider: str
    endpoint: str
    key_env: str
    prompt: str
    video_input: Literal["video_url", "frames", "none"]
    window_seconds: int
    stream_text: bool
    frame_count: int


class ModelAttempt(DTO):
    key: str
    elapsed_ms: int = 0
    status: Literal["ok", "error"] = "error"
    input_tokens: int | None = None
    output_tokens: int | None = None


class CollectionModel:
    def __init__(
        self,
        before: Callable[[str, str], Awaitable[str]],
        after: Callable[[ModelAttempt], Awaitable[None]],
    ):
        self.before = before
        self.after = after
        self.models = ModelProviderRegistry()
        self.profiles = PromptRegistry()
        self.prompts = PromptManager()
        self.clients: dict[str, AsyncOpenAI] = {}
        self.visual_limits: dict[str, asyncio.Semaphore] = {}

    def visual_limit(self, model_id: str | None) -> asyncio.Semaphore:
        model = self.models.get_model_config(
            model_id or self.models.get_scene_model_id("collection.visual")
        )
        if model is None:
            raise ValueError("视觉模型配置缺失")
        if model.id not in self.visual_limits:
            self.visual_limits[model.id] = asyncio.Semaphore(model.concurrency)
        return self.visual_limits[model.id]

    def scene(self, task: str, model_id: str | None = None) -> Scene:
        name = f"collection.{task}"
        model = self.models.get_model_config(
            model_id or self.models.get_scene_model_id(name)
        )
        provider = self.models.get_provider_config(model.provider if model else None)
        prompt = self.profiles.get_prompt_key(name, None, False)
        if not model or not provider or not prompt:
            raise ValueError(f"场景配置不完整 {name}")
        if task == "visual" and model.video_input == "none":
            raise ValueError("该模型未配置视觉输入")
        return Scene(
            model=model.model_name,
            provider=model.provider,
            endpoint=os.getenv(provider.base_url_env or "") or provider.base_url,
            stream_text=model.stream_text,
            frame_count=model.frame_count,
            video_input=model.video_input,
            window_seconds=model.window_seconds or settings.COLLECTION_VISUAL_WINDOW_S,
            key_env=provider.api_key_env,
            prompt=prompt,
        )

    async def generate(
        self,
        task: str,
        context: str,
        schema: type[T],
        clip: Path | None = None,
        model_id: str | None = None,
    ) -> T:
        scene = self.scene(task, model_id)
        if scene.provider not in self.clients:
            key = os.getenv(scene.key_env)
            if not key:
                raise ValueError(f"缺少 {scene.key_env}")
            self.clients[scene.provider] = AsyncOpenAI(
                api_key=key,
                base_url=scene.endpoint,
                timeout=settings.COLLECTION_MODEL_TIMEOUT_S,
                max_retries=0,
            )
        prompt = self.prompts.get_prompt(scene.prompt, context=context)
        if not prompt.system or not prompt.user:
            raise ValueError(f"提示词缺失 {scene.prompt}")
        content = [{"type": "text", "text": prompt.user}]
        if clip and scene.video_input == "frames":
            for frame in await asyncio.to_thread(
                sample_frames, clip, scene.frame_count
            ):
                data = base64.b64encode(frame.jpeg).decode("ascii")
                content.extend(
                    [
                        {"type": "text", "text": f"片内 {frame.seconds:.2f} 秒"},
                        {
                            "type": "image_url",
                            "image_url": {"url": "data:image/jpeg;base64," + data},
                        },
                    ]
                )
        elif clip:
            data = base64.b64encode(clip.read_bytes()).decode("ascii")
            content.insert(
                0,
                {
                    "type": "video_url",
                    "video_url": {"url": "data:video/mp4;base64," + data},
                },
            )
        messages = [
            {"role": "system", "content": prompt.system},
            {"role": "user", "content": content},
        ]
        for attempt in range(2):
            kwargs = (
                {"extra_body": {"thinking": {"type": "disabled"}}}
                if scene.provider == "zhipu"
                else {}
            )
            client = self.clients[scene.provider]
            metering = ModelAttempt(key=await self.before(task, scene.model))
            started = time.monotonic()
            try:
                if scene.stream_text:
                    stream = await client.chat.completions.create(
                        model=scene.model,
                        messages=messages,
                        modalities=["text"],
                        stream=True,
                        stream_options={"include_usage": True},
                    )
                    parts = []
                    async with stream:
                        async for chunk in stream:
                            if chunk.choices and chunk.choices[0].delta.content:
                                parts.append(chunk.choices[0].delta.content)
                            if chunk.usage:
                                metering.input_tokens = chunk.usage.prompt_tokens
                                metering.output_tokens = chunk.usage.completion_tokens
                                logger.info(
                                    "Model usage %s %s input=%s output=%s",
                                    task,
                                    scene.model,
                                    chunk.usage.prompt_tokens,
                                    chunk.usage.completion_tokens,
                                )
                    raw = "".join(parts).strip()
                else:
                    response = await client.chat.completions.create(
                        model=scene.model, messages=messages, **kwargs
                    )
                    if response.usage:
                        metering.input_tokens = response.usage.prompt_tokens
                        metering.output_tokens = response.usage.completion_tokens
                        logger.info(
                            "Model usage %s %s input=%s output=%s",
                            task,
                            scene.model,
                            response.usage.prompt_tokens,
                            response.usage.completion_tokens,
                        )
                    raw = (response.choices[0].message.content or "").strip()
                metering.status = "ok"
            finally:
                metering.elapsed_ms = round((time.monotonic() - started) * 1000)
                await self.after(metering)
            raw = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", raw, flags=re.I)
            try:
                return schema.model_validate_json(raw)
            except ValidationError:
                if attempt:
                    raise ValueError(
                        f"{scene.model} 返回的 {task} 数据不符合格式"
                    ) from None
                messages.append(
                    {
                        "role": "user",
                        "content": json.dumps(
                            schema.model_json_schema(), ensure_ascii=False
                        ),
                    }
                )
        raise AssertionError("unreachable")
