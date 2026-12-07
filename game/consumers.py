"""Receive-only Channels consumer for lobby snapshots."""

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from .snapshots import lobby_snapshot, user_is_lobby_member


class LobbyConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self) -> None:
        self.lobby_id = int(self.scope["url_route"]["kwargs"]["lobby_id"])
        user = self.scope["user"]
        if not user.is_authenticated or not await self.is_member():
            await self.close(code=4403)
            return
        self.group_name = f"lobby_{self.lobby_id}"
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()
        await self.send_json(
            {
                "type": "lobby_updated",
                "snapshot": await self.get_snapshot(),
            }
        )

    async def disconnect(self, close_code: int) -> None:
        if hasattr(self, "group_name"):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def receive(self, text_data=None, bytes_data=None) -> None:
        await self.close(code=1008)

    async def lobby_snapshot(self, event: dict) -> None:
        await self.send_json(
            {"type": event["event_type"], "snapshot": event["snapshot"]}
        )

    @database_sync_to_async
    def is_member(self) -> bool:
        return user_is_lobby_member(self.lobby_id, self.scope["user"])

    @database_sync_to_async
    def get_snapshot(self) -> dict:
        return lobby_snapshot(self.lobby_id)
