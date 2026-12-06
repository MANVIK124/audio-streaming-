# Audio Forwarder

Play Android phone or tablet audio through your Windows PC over Wi-Fi. Connect one pair of headphones to Windows to hear both PC and Android audio together. The Windows app uses scrcpy in audio-only mode.

## Android to Windows

You need Android 11 or newer, a Windows x64 PC, and a Wi-Fi network that both devices can join. Select your headphones under **Settings → System → Sound → Output** on Windows. On Android, enable **Developer options → Wireless debugging**. On Android 11, keep the device unlocked while starting the stream.

### First run

1. Download or clone this repository and double-click `Open-AndroidAudio.cmd` in the project folder. On first launch the app downloads a pinned scrcpy release and checks its SHA-256 checksum.
2. Expand **Pair a new Android device**. On Android, tap **Pair device with pairing code**, then enter its address and six-digit code in the app and select **Pair device**.
3. Go back to Android's main **Wireless debugging** screen. Copy that address and port into **Connection address**, then select **Start listening**. Android uses separate ports for pairing and playback connections.
4. Play music or a video on Android. Select **Stop listening** in the app to end the stream.

### Start again

Enable Wireless debugging and open the app. If one wireless device is already connected, you can leave **Connection address** blank and select **Start listening**. Otherwise enter the current address and port from the main Wireless debugging screen. The port can change when Wireless debugging restarts.

The terminal launcher is also available. Run `Start-AndroidAudio.cmd` from the project folder and follow the prompts, or pass the address or pairing flag directly. Press **Ctrl+C** to stop a terminal stream.

```powershell
.\Start-AndroidAudio.cmd -ConnectAddress 192.168.1.50:37001
.\Start-AndroidAudio.cmd -Pair
```

The launcher uses uncompressed audio and a 200 ms buffer, the settings that resolved crackling in the live test. The buffer adds delay, which may be noticeable for games or video. If pairing or connection fails, check that both devices are on the same Wi-Fi and use the current address and port. For Android setup details, see the [Android wireless debugging guide](https://developer.android.com/studio/run/device#wireless) and [scrcpy audio documentation](https://github.com/Genymobile/scrcpy/blob/master/doc/audio.md).

## Optional Python streaming tools

The Python tools capture a computer's microphone or desktop audio and send it to another computer or a phone browser. The Android-to-Windows launcher above runs independently of these tools.

## Test with a phone or tablet

Connect your headphones to the phone or tablet. Put it on the same Wi-Fi as the Windows PC that will run the relay. After setting up Python as shown below, use `ipconfig` to find the PC's Wi-Fi IPv4 address and substitute it for `192.168.1.50`.

```powershell
.\.venv\Scripts\python.exe mobile_receiver.py --bind 192.168.1.50 --demo
```

Open `http://192.168.1.50:8765/` in the phone or tablet browser and tap **Start listening**. The page should report two sources. Listen for two pitches that periodically overlap. Keep the tab open and the screen awake during the test. If the page cannot connect, check that your Wi-Fi allows device-to-device connections and that Windows Firewall permits inbound TCP port 8765 on that network.

For live audio, stop the demo and restart `mobile_receiver.py` without `--demo`. Run a sender on each computer whose audio you want to hear. On each machine, select its own input ID using `devices.py`.

```powershell
.\.venv\Scripts\python.exe sender.py --host 192.168.1.50 --input-device 32 --profile music
```

The mobile listener mixes the independent feeds as they arrive. Use this prototype only on a trusted local network because the audio connection is unencrypted and unauthenticated.

## Set up and list devices

Run these commands in PowerShell on both machines using Python 3.10 or newer.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe devices.py
```

Pick an ID with input channels on the source and an ID with output channels on the destination. IDs are local to each machine. Omit the device flags to use the system defaults.

For Windows desktop audio with VB-CABLE, choose **CABLE Input** as the Windows or app playback device. Choose the **CABLE Output** recording device ID as the sender's `--input-device`. For Windows listening on the source PC as well, configure monitoring separately and choose a physical playback device for that monitor.

If your device list includes **Stereo Mix**, you can try that input with the `music` profile. Play desktop audio through the audio hardware that provides the Stereo Mix endpoint.

Use the same profile on both endpoints. Try the `music` profile if your endpoint rejects 16 kHz.

| Profile | Sample rate | Channels | Frames per chunk | Three-chunk buffer |
| --- | ---: | ---: | ---: | ---: |
| `voice` (default) | 16,000 Hz | 1 | 512 | 96 ms |
| `music` | 48,000 Hz | 2 | 1024 | 64 ms |

Both profiles use signed 16-bit PCM. Buffer duration excludes device and network latency.

## Verify local audio

Substitute your device IDs for the examples. On the machine used for verification, input `35` was the WDM-KS microphone array for `voice`, input `32` was the WDM-KS Stereo Mix endpoint for `music`, and output `4` was the Realtek headphones for both profiles. Use headphones when testing a microphone to avoid feedback. Press Ctrl+C to stop.

```powershell
.\.venv\Scripts\python.exe audio_engine.py --input-device 35 --output-device 4 --profile voice
```

## Stream over localhost, then the LAN

Start the receiver first in one terminal, then start the sender in another. The receiver prints when playback starts after three chunks. The sender retries two seconds after a connection failure.

```powershell
.\.venv\Scripts\python.exe receiver.py --output-device 4 --profile voice
.\.venv\Scripts\python.exe sender.py --input-device 35 --profile voice
```

For the LAN test, connect both machines to the same local network. Use `ipconfig` on the receiver to find its IPv4 address, then replace `192.168.1.50` below with that address. On the receiver, allow inbound TCP port 8765 in Windows Defender Firewall for the private network. The stream uses plain WebSockets and is intended for a trusted LAN.

```powershell
# Receiver
.\.venv\Scripts\python.exe receiver.py --bind 192.168.1.50 --output-device 4 --profile voice
# Sender
.\.venv\Scripts\python.exe sender.py --host 192.168.1.50 --input-device 35 --profile voice
```

## License

This repository is licensed under the [MIT License](LICENSE). The launcher downloads [scrcpy](https://github.com/Genymobile/scrcpy), which is distributed upstream under the Apache License 2.0. Downloaded tools are kept in the ignored `.tools/` directory.
