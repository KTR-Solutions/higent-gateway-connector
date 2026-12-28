import asyncio
import json
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import agent


class HeartbeatTests(unittest.IsolatedAsyncioTestCase):
    async def test_continuous_dials_do_not_postpone_heartbeats(self):
        elapsed = 0
        sent = []

        async def receive():
            nonlocal elapsed
            if elapsed == 100:
                raise asyncio.CancelledError
            elapsed += 4
            return json.dumps({"type": "dial", "streamId": str(elapsed)})

        ws = AsyncMock()
        ws.recv.side_effect = receive
        ws.send.side_effect = lambda data: sent.append((elapsed, json.loads(data)))
        connection = MagicMock()
        connection.__aenter__.return_value = ws
        with (
            patch.object(agent, "monotonic", lambda: elapsed),
            patch.object(agent, "_agent_url", return_value="ws://broker"),
            patch.object(agent.websockets, "connect", return_value=connection),
            patch.object(agent, "_handle_dial", new_callable=AsyncMock) as dial,
            self.assertRaises(asyncio.CancelledError),
        ):
            await agent._run()

        self.assertEqual(dial.call_count, 25)
        self.assertEqual(sent, [(t, {"type": "heartbeat"}) for t in range(20, 101, 20)])
