# jarvisdesktop

A voice-controlled AI assistant for Windows. Say "Jarvis", ask for what you need, and watch almost any object appear as a glowing 3D hologram.

![Jarvis showing a 3D brain](docs/preview.png)

## Features

- **Voice control:** a wake word, natural conversation and spoken replies
- **Private speech:** your voice is turned into text on your own PC, so no audio is sent online
- **3D holograms:** name an object, then spin it, zoom in or take it apart. You can also load your own STL files
- **PC control:** open apps and websites, find files, and control music and volume

<details>
<summary><b>More features</b></summary>

- **Linked accounts:** read-only Gmail, plus GitHub repositories, commits, issues and builds
- **Everyday help:** weather, news, timers, reminders, to-do lists and a daily briefing
- **Smart home:** switch ESP32 devices on and off over WiFi
- **Background mode:** keeps listening from the system tray. Press `Ctrl+Alt+J` to open it

</details>

## Install

1. Download `JarvisSetup.zip` from [Releases](../../releases).
2. Extract it and run `JarvisSetup.exe`.
3. Follow the setup wizard.

<details>
<summary><b>Requirements and first start</b></summary>

You need 64-bit Windows 10 or 11. Python and administrator rights aren't required. The installer isn't signed, so Windows may show an "unknown publisher" warning.

On first start, Jarvis downloads a better speech model (about 490 MB, once). It uses about 1 GB of RAM. For slower computers, choose **Settings > Hearing > Light**.

Normal conversation and new 3D designs need a [Gemini API key](https://aistudio.google.com/apikey). Built-in commands work without one.

</details>

<details>
<summary><b>Voice commands</b></summary>

| Say | What happens |
|---|---|
| "Jarvis, brief me" | Weather, tasks and system status |
| "Jarvis, show me a brain" | Projects a 3D brain |
| "Take it apart" | Separates the model and labels its parts |
| "Jarvis, set a timer for ten minutes" | Starts a timer |
| "Jarvis, check my GitHub" | Summarises your repositories |
| "Jarvis, what's happening in Tokyo?" | Local time, weather and headlines |
| "Jarvis, open Spotify" | Opens the app or website |

</details>

<details>
<summary><b>Safety and privacy</b></summary>

- Jarvis asks before it reads files or full emails, or looks at your screen or camera.
- Shutting down, recycling files and running PowerShell need a mouse click. A voice can't approve them.
- After reading emails, web pages or files, it asks before acting, to guard against hidden instructions.
- On Windows, account keys are encrypted with your Windows login and stored on your PC.
- With Gemini linked, your messages and any content you approve are sent to Google. This includes email senders and subjects, and GitHub details you ask about.

</details>

## Known issues

**Version 2.2 doesn't start if the battery is below 20% and not charging.** Plug in the charger, then open it.

<details>
<summary><b>Other known issues</b></summary>

- Speech recognition works in English and some European languages, but not Arabic.
- It sometimes mistakes the name "Travis" for "Jarvis".
- Gemini can be busy at times. If you see error 503, wait a minute and try again.

</details>

<details>
<summary><b>Project structure</b></summary>

```text
app/
  main.py      Window, setup wizard, settings and tray icon
  engine.py    Commands, safety rules, accounts and Gemini
  voice.py     Wake word, speech recognition and speech
  stage.py     3D hologram drawing and STL loading
  shapes.py    3D model builder
  data/        Built-in 3D models
```

</details>

<details>
<summary><b>Built with</b></summary>

Python, [Qt for Python](https://doc.qt.io/qtforpython-6/), [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), NVIDIA Parakeet, Piper, OpenCV, NumPy and Google Gemini.

These parts have their own licenses, including the GPL for espeak-ng. See the `licenses` folder in the installed app.

</details>

## Disclaimer

This is a personal fan project. It isn't affiliated with or endorsed by Marvel, Disney or Google.

## Author

Made by Yamen.
