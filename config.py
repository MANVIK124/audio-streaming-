"""Shared PCM profiles and network defaults."""

from dataclasses import dataclass


@dataclass(frozen=True)
class AudioProfile:
    samplerate: int
    channels: int
    blocksize: int

    @property
    def chunk_bytes(self) -> int:
        return self.blocksize * self.channels * 2

    @property
    def subprotocol(self) -> str:
        return f"pcm-s16le.{self.samplerate}.{self.channels}.{self.blocksize}"

    def stream_settings(self) -> dict[str, int | str]:
        return dict(
            samplerate=self.samplerate,
            channels=self.channels,
            blocksize=self.blocksize,
            dtype="int16",
            latency="low",
        )


PROFILES = {
    "voice": AudioProfile(samplerate=16000, channels=1, blocksize=512),
    "music": AudioProfile(samplerate=48000, channels=2, blocksize=1024),
}
DEFAULT_PROFILE = "voice"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
QUEUE_CHUNKS = 20
JITTER_CHUNKS = 3
RETRY_SECONDS = 2
