"""One-way WebSocket transport for binary PCM blocks."""

import asyncio
from collections.abc import Callable
from queue import Empty, Queue

from websockets.asyncio.client import connect
from websockets.asyncio.server import ServerConnection, serve
from websockets.exceptions import ConnectionClosed, InvalidURI, WebSocketException
from websockets.protocol import State

from config import RETRY_SECONDS, AudioProfile


async def send_audio(uri: str, profile: AudioProfile, chunks: Queue[bytes]) -> None:
    while True:
        print(f"Connecting to {uri}.", flush=True)
        try:
            async with connect(
                uri,
                subprotocols=[profile.subprotocol],
                compression=None,
                proxy=None,
                open_timeout=5,
                close_timeout=1,
                ping_interval=5,
                ping_timeout=5,
            ) as connection:
                try:
                    while True:
                        chunks.get_nowait()
                except Empty:
                    pass
                print("Connected. Streaming audio.", flush=True)
                while connection.state is State.OPEN:
                    try:
                        chunk = await asyncio.to_thread(chunks.get, True, 0.25)
                    except Empty:
                        continue
                    await connection.send(chunk)
        except InvalidURI:
            raise
        except (OSError, TimeoutError, WebSocketException) as error:
            print(f"Connection ended: {error}", flush=True)
        print(f"Retrying in {RETRY_SECONDS} seconds.", flush=True)
        await asyncio.sleep(RETRY_SECONDS)


async def receive_audio(
    host: str, port: int, profile: AudioProfile, on_chunk: Callable[[bytes], None]
) -> None:
    active_sender = asyncio.Lock()
    playback_error = asyncio.get_running_loop().create_future()

    async def handle(connection: ServerConnection) -> None:
        if active_sender.locked():
            await connection.close(code=1013, reason="Receiver already has a sender")
            return

        async with active_sender:
            print(f"Sender connected from {connection.remote_address}.", flush=True)
            try:
                async for chunk in connection:
                    if not isinstance(chunk, bytes) or len(chunk) != profile.chunk_bytes:
                        await connection.close(code=1003, reason="Expected a PCM block")
                        return
                    try:
                        on_chunk(chunk)
                    except Exception as error:
                        if not playback_error.done():
                            playback_error.set_exception(error)
                        return
            except ConnectionClosed:
                pass
            finally:
                print("Sender disconnected.", flush=True)

    async with serve(
        handle,
        host,
        port,
        subprotocols=[profile.subprotocol],
        compression=None,
        origins=[None],
        max_size=profile.chunk_bytes,
        close_timeout=1,
        ping_interval=5,
        ping_timeout=5,
    ) as server:
        addresses = ", ".join(str(sock.getsockname()) for sock in server.sockets)
        print(f"Listening on {addresses}. Waiting for audio.", flush=True)
        await playback_error
