"""List the audio device IDs reported by PortAudio on this machine."""

import sounddevice as sd


if __name__ == "__main__":
    print(sd.query_devices())
