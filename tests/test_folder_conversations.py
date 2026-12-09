from contextlib import asynccontextmanager
import unittest
from unittest.mock import MagicMock, patch
from uuid import uuid4

from src.domain.account import ChatEntry, ChatPage
from src.domain.collections import Answer, Question, Turn
from src.models.accounts import ConversationExchange
from src.repositories.account_repo import ConversationRepo
from src.services import conversations


class FolderConversationsTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.repo = MagicMock(spec=ConversationRepo)

        @asynccontextmanager
        async def transaction(_):
            yield self.repo

        self.enterContext(patch.object(conversations, "exchange", transaction))
        self.generate = self.enterContext(
            patch.object(conversations.folder_chat, "answer")
        )
        self.history = self.enterContext(
            patch.object(conversations, "conversation_page")
        )
        self.limit = self.enterContext(patch.object(conversations, "limit"))
        self.message = Question(
            question="继续",
            message_id=uuid4(),
            history=[Turn(role="assistant", text="其他会话")],
        )

    async def test_continue_from_saved_folder_history_only(self):
        self.repo.existing.return_value = None
        self.history.return_value = ChatPage(
            entries=[ChatEntry(role="user", text="原问题")]
        )
        self.generate.return_value = Answer(text="回答", citations=[], tools=[])
        await conversations.ask_folder("owner", "folder", self.message)
        self.repo.require_folder.assert_awaited_once_with("owner", "folder")
        self.history.assert_awaited_once_with(None, folder_id="folder", limit=6)
        _, _, request = self.generate.await_args.args
        self.assertEqual(request.history, [Turn(role="user", text="原问题")])
        self.assertEqual(self.repo.save.call_args.kwargs["folder_id"], "folder")

    async def test_idempotent_retry_returns_the_saved_reply(self):
        self.repo.existing.return_value = ConversationExchange(
            id="existing",
            folder_id="folder",
            question="继续",
            reply="以前的回复",
            citations=[],
        )
        reply = await conversations.ask_folder("owner", "folder", self.message)
        self.assertEqual(reply.text, "以前的回复")
        self.limit.assert_not_awaited()
        self.generate.assert_not_awaited()
        self.repo.save.assert_not_called()
