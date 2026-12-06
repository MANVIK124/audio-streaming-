"""Capture audio and forward it to a WebSocket receiver."""

import argparse
import asyncio
from queue import Queue

import sounddevice as sd
from websockets.exceptions import InvalidURI

from audio_engine import open_capture
from config import DEFAULT_HOST, DEFAULT_PORT, DEFAULT_PROFILE, PROFILES, QUEUE_CHUNKS
from transport import send_audio


def main() -> None:
    parser = argparse.ArgumentParser(description="Send captured audio over WebSocket.")
    parser.add_argument("--host", default=DEFAULT_HOST, help="Receiver hostname or IP")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--input-device", type=int, help="Input ID from devices.py")
    parser.add_argument("--profile", choices=PROFILES, default=DEFAULT_PROFILE)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")

    host = f"[{args.host}]" if ":" in args.host and not args.host.startswith("[") else args.host
    profile = PROFILES[args.profile]
    chunks: Queue[bytes] = Queue(maxsize=QUEUE_CHUNKS)
    try:
        with open_capture(profile, args.input_device, chunks):
            asyncio.run(send_audio(f"ws://{host}:{args.port}", profile, chunks))
    except KeyboardInterrupt:
        pass
    except (sd.PortAudioError, InvalidURI, ValueError) as error:
        parser.exit(1, f"Sender error: {error}\n")


if __name__ == "__main__":
    main()
