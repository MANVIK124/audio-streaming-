"""Relay independent PCM sources to a phone or tablet on the local network."""

import argparse
import asyncio
import itertools
import json
from http import HTTPStatus
from pathlib import Path

import numpy as np
from websockets.asyncio.server import ServerConnection, serve
from websockets.exceptions import ConnectionClosed

from config import DEFAULT_HOST, DEFAULT_PORT, PROFILES, QUEUE_CHUNKS, AudioProfile


LISTENER_PROTOCOL = "pcm-listener"
SOURCE_PROFILES = {profile.subprotocol: profile for profile in PROFILES.values()}


class AudioRelay:
    def __init__(self):
        self.sources: dict[int, AudioProfile] = {}
        self.listeners: set[asyncio.Queue[str | bytes]] = set()
        self.source_ids = itertools.count(1)

    def publish(self, message: str | bytes) -> None:
        for pending in self.listeners:
            if pending.full():
                while not pending.empty():
                    pending.get_nowait()
                if isinstance(message, bytes):
                    pending.put_nowait(self.status())
            pending.put_nowait(message)

    def status(self) -> str:
        return json.dumps({
            "sources": {
                source: [profile.samplerate, profile.channels]
                for source, profile in self.sources.items()
            }
        })

    def add_source(self, profile: AudioProfile) -> int:
        source = next(self.source_ids)
        self.sources[source] = profile
        self.publish(self.status())
        return source

    def remove_source(self, source: int) -> None:
        del self.sources[source]
        self.publish(self.status())

    async def handle(self, connection: ServerConnection) -> None:
        try:
            if connection.request.path == "/listen":
                await self.listen(connection)
            else:
                await self.receive(connection, SOURCE_PROFILES[connection.subprotocol])
        except ConnectionClosed:
            pass

    async def receive(self, connection: ServerConnection, profile: AudioProfile) -> None:
        source = self.add_source(profile)
        prefix = source.to_bytes(4, "little")
        print(f"Source {source} connected from {connection.remote_address}.", flush=True)
        try:
            async for chunk in connection:
                if not isinstance(chunk, bytes) or len(chunk) != profile.chunk_bytes:
                    await connection.close(code=1003, reason="Expected a PCM block")
                    return
                self.publish(prefix + chunk)
        finally:
            self.remove_source(source)
            print(f"Source {source} disconnected.", flush=True)

    async def listen(self, connection: ServerConnection) -> None:
        pending: asyncio.Queue[str | bytes] = asyncio.Queue(maxsize=QUEUE_CHUNKS)
        self.listeners.add(pending)
        pending.put_nowait(self.status())
        print(f"Listener connected from {connection.remote_address}.", flush=True)

        async def send_pending():
            while True:
                await connection.send(await pending.get())

        sender = asyncio.create_task(send_pending())
        closed = asyncio.create_task(connection.wait_closed())
        try:
            done, _ = await asyncio.wait({sender, closed}, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        finally:
            self.listeners.discard(pending)
            for task in (sender, closed):
                task.cancel()
            await asyncio.gather(sender, closed, return_exceptions=True)
            print("Listener disconnected.", flush=True)

    async def demo(self) -> None:
        profile = PROFILES["music"]
        sources = [self.add_source(profile) for _ in range(2)]
        tones = [(source.to_bytes(4, "little"), pitch, offset)
                 for source, pitch, offset in zip(sources, (440, 660), (0, 0.65))]
        loop = asyncio.get_running_loop()
        start = loop.time()
        period = profile.blocksize / profile.samplerate
        block = 0
        try:
            while True:
                time = (block * profile.blocksize + np.arange(profile.blocksize)) / profile.samplerate
                for prefix, pitch, offset in tones:
                    beat = (time + offset) % 2.6
                    envelope = np.clip(np.minimum(beat, 1.05 - beat) * 35, 0, 1)
                    samples = (4000 * envelope * np.sin(2 * np.pi * pitch * time)).astype("<i2")
                    stereo = np.repeat(samples, profile.channels).astype("<i2", copy=False)
                    self.publish(prefix + stereo.tobytes())
                block = max(block + 1, int((loop.time() - start) / period))
                await asyncio.sleep(max(0, start + block * period - loop.time()))
        finally:
            for source in sources:
                self.remove_source(source)


async def run(host: str, port: int, demo: bool) -> None:
    relay = AudioRelay()
    page = Path(__file__).with_name("mobile_listener.html").read_text(encoding="utf-8")

    def route(connection, request):
        upgrade = request.headers.get("Upgrade", "").lower() == "websocket"
        if request.path == "/" and not upgrade:
            response = connection.respond(HTTPStatus.OK, page)
            del response.headers["Content-Type"]
            response.headers["Content-Type"] = "text/html; charset=utf-8"
            response.headers["Cache-Control"] = "no-store"
            return response
        expected_origin = f"http://{request.headers.get('Host')}" if request.path == "/listen" else None
        if request.path not in ("/", "/listen"):
            return connection.respond(HTTPStatus.NOT_FOUND, "Not found\n")
        if request.headers.get("Origin") != expected_origin:
            return connection.respond(HTTPStatus.FORBIDDEN, "Unexpected origin\n")

    def choose_protocol(connection, offered):
        allowed = (LISTENER_PROTOCOL,) if connection.request.path == "/listen" else SOURCE_PROFILES
        return next((protocol for protocol in offered if protocol in allowed), None)

    async def handle(connection):
        if connection.subprotocol is None:
            await connection.close(code=1002, reason="Unsupported audio protocol")
            return
        await relay.handle(connection)

    async with serve(
        handle, host, port, process_request=route, select_subprotocol=choose_protocol,
        subprotocols=[LISTENER_PROTOCOL, *SOURCE_PROFILES], compression=None,
        max_size=max(profile.chunk_bytes for profile in PROFILES.values()), close_timeout=1,
    ):
        address = f"[{host}]" if ":" in host else host
        print(f"Open http://{address}:{port}/ on your phone or tablet.", flush=True)
        if demo:
            await relay.demo()
        else:
            await asyncio.Future()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--demo", action="store_true", help="Provide two synthetic audio sources")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    try:
        asyncio.run(run(args.bind, args.port, args.demo))
    except KeyboardInterrupt:
        pass
    except OSError as error:
        parser.exit(1, f"Mobile receiver error: {error}\n")
