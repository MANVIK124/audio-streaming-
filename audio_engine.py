"""Bounded PCM queues, PortAudio callbacks, and a local loopback check."""

import argparse
from queue import Empty, Full, Queue

import numpy as np
import sounddevice as sd

from config import DEFAULT_PROFILE, JITTER_CHUNKS, PROFILES, QUEUE_CHUNKS, AudioProfile


def push_latest(chunks: Queue[bytes], chunk: bytes) -> None:
    """Keep recent audio when the single producer outpaces playback."""
    try:
        chunks.put_nowait(chunk)
    except Full:
        try:
            chunks.get_nowait()
        except Empty:
            pass
        chunks.put_nowait(chunk)


def open_capture(profile: AudioProfile, device: int | None, chunks: Queue[bytes]):
    def capture(indata, frames, time_info, status):
        if frames == profile.blocksize:
            push_latest(chunks, indata.astype("<i2", copy=False).tobytes())

    return sd.InputStream(device=device, callback=capture, **profile.stream_settings())


class Playback:
    def __init__(self, profile: AudioProfile, device: int | None):
        self.chunks: Queue[bytes] = Queue(maxsize=QUEUE_CHUNKS)
        self.started = False
        self.primed = False
        self.stream = sd.OutputStream(
            device=device, callback=self._render, **profile.stream_settings()
        )

    def enqueue(self, chunk: bytes) -> None:
        push_latest(self.chunks, chunk)
        if not self.started and self.chunks.qsize() >= JITTER_CHUNKS:
            self.stream.start()
            self.started = True
            print("Playing buffered audio.", flush=True)

    def _render(self, outdata, frames, time_info, status):
        if self.primed or self.chunks.qsize() >= JITTER_CHUNKS:
            try:
                chunk = self.chunks.get_nowait()
            except Empty:
                self.primed = False
            else:
                samples = np.frombuffer(chunk, dtype="<i2")
                if samples.size == outdata.size:
                    outdata[:] = samples.reshape(outdata.shape)
                    self.primed = True
                    return
        outdata.fill(0)

    def close(self) -> None:
        self.stream.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Play captured audio on this machine.")
    parser.add_argument("--input-device", type=int, help="Input ID from devices.py")
    parser.add_argument("--output-device", type=int, help="Output ID from devices.py")
    parser.add_argument("--profile", choices=PROFILES, default=DEFAULT_PROFILE)
    args = parser.parse_args()
    profile = PROFILES[args.profile]
    chunks: Queue[bytes] = Queue(maxsize=QUEUE_CHUNKS)

    try:
        playback = Playback(profile, args.output_device)
        try:
            with open_capture(profile, args.input_device, chunks):
                print("Waiting for captured audio. Press Ctrl+C to stop.", flush=True)
                while True:
                    try:
                        chunk = chunks.get(timeout=0.25)
                    except Empty:
                        continue
                    playback.enqueue(chunk)
        finally:
            playback.close()
    except KeyboardInterrupt:
        pass
    except (sd.PortAudioError, ValueError) as error:
        parser.exit(1, f"Audio error: {error}\n")


if __name__ == "__main__":
    main()
