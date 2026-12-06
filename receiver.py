"""Receive PCM blocks and play them through a local audio device."""

import argparse
import asyncio

import sounddevice as sd

from audio_engine import Playback
from config import DEFAULT_HOST, DEFAULT_PORT, DEFAULT_PROFILE, PROFILES
from transport import receive_audio


def main() -> None:
    parser = argparse.ArgumentParser(description="Play audio received over WebSocket.")
    parser.add_argument("--bind", default=DEFAULT_HOST, help="Local address to listen on")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--output-device", type=int, help="Output ID from devices.py")
    parser.add_argument("--profile", choices=PROFILES, default=DEFAULT_PROFILE)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")

    profile = PROFILES[args.profile]
    try:
        playback = Playback(profile, args.output_device)
        try:
            asyncio.run(receive_audio(args.bind, args.port, profile, playback.enqueue))
        finally:
            playback.close()
    except KeyboardInterrupt:
        pass
    except (sd.PortAudioError, OSError, ValueError) as error:
        parser.exit(1, f"Receiver error: {error}\n")


if __name__ == "__main__":
    main()
