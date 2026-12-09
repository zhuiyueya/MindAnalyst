from uuid import uuid4

from src.core.config import settings
from src.domain.collections import Question, Answer, Turn
from src.domain.account import ChatPage
from src.services import folder_chat
from src.repositories.collection_repo import digest, repository
from src.repositories.account_repo import (
    conversation_page,
    exchange,
    conversation as history,
)
from src.services.accounts import limit
from src.services.collection_agent import answer


async def ask(
    owner: str, cid: str, question: Question, asset_id: str | None = None
) -> Answer:
    key = digest(cid, str(question.message_id or uuid4()))
    if asset_id:
        key = digest("video-chat", key, asset_id)
    async with exchange(cid) as repo:
        if asset_id:
            await repo.library_member(cid, asset_id)
            if question.playback and question.playback.asset_id != asset_id:
                raise ValueError("播放位置与当前视频不一致")
        existing = await repo.existing(key)
        if existing:
            if existing.question != question.question:
                raise ValueError("该消息编号已被使用")
            return Answer(text=existing.reply, citations=existing.citations, tools=[])
        await limit("chat:" + owner, settings.DAILY_CHAT_LIMIT, 86400)
        previous = await history(cid, asset_id)
        turns = [Turn(role=m.role, text=m.text[:8000]) for m in previous[-12:]]
        result = await answer(
            cid, question.model_copy(update={"history": turns}), asset_id
        )
        viewed = (
            asset_id
            or question.viewed_asset_id
            or (question.playback and question.playback.asset_id)
        )
        if viewed:
            await repo.touch_video(cid, viewed)
        repo.save(key, cid, question.question, result, asset_id)
        return result


async def folder_history(owner: str, fid: str, before: str | None = None) -> ChatPage:
    async with repository() as repo:
        await repo.require_folder(owner, fid)
    return await conversation_page(None, folder_id=fid, before=before)


async def ask_folder(owner: str, fid: str, question: Question) -> Answer:
    key = digest("folder-chat", fid, str(question.message_id or uuid4()))
    async with exchange(digest("folder-chat", fid)) as repo:
        await repo.require_folder(owner, fid)
        existing = await repo.existing(key)
        if existing:
            if existing.question != question.question:
                raise ValueError("该消息编号已被使用")
            return Answer(text=existing.reply, citations=existing.citations, tools=[])
        await limit("chat:" + owner, settings.DAILY_CHAT_LIMIT, 86400)
        previous = await conversation_page(None, folder_id=fid, limit=6)
        turns = [Turn(role=m.role, text=m.text[:8000]) for m in previous.entries]
        result = await folder_chat.answer(
            owner, fid, question.model_copy(update={"history": turns})
        )
        repo.save(key, None, question.question, result, folder_id=fid)
        return result


async def video_history(cid: str, aid: str, before: str | None = None) -> ChatPage:
    async with repository() as repo:
        await repo.library_member(cid, aid)
    return await conversation_page(cid, aid, before=before)
