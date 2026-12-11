# F.R.I.D.A.Y. — Autonomous AI Desktop Assistant

A real, Windows 11 autonomous AI desktop operating assistant powered by **NVIDIA NIM** (`nvidia/nemotron-3.5-lightning-30b-a3b` + `nvidia/nemotron-3.5-super-vl-120b-a12b`), **Groq** (fallback LLM + Whisper STT `whisper-large-v3-turbo`), **Fish Audio** (`s3-pro` / `s2.1-pro-free` + Windows SAPI voice backup), **LangGraph** multi-agent orchestration, **Playwright** browser automation, **PyWebView** native desktop window, and **Windows UI Automation** (`PyAutoGUI`, `Pywinauto`, `pygetwindow`, `psutil`, `nvidia-smi`).

## Features

- **AI Brain (NVIDIA NIM + Groq):** Streaming responses, multi-step tool calling, conversation memory, Whisper STT (`whisper-large-v3-turbo`) with audio DSP enhancement (DC removal, 85 Hz high-pass filter, AGC, 420 ms pre-roll VAD), and Vision screen awareness.
- **Voice (Fish Audio + Windows Backup):** Dedicated FRIDAY voice (`5bbd039a382c483fa5f6a1fed89d0b2c`), response chunking, disk caching, configurable speed/volume, speech interruption, echo gating, and automatic fallback.
- **Voice Interaction Modes:** `"Hey Friday"` wake-word mode, Continuous listening, Push-to-Talk, and Text-only privacy mode with live microphone status & mute toggle.
- **Minimal Full-Page `SiriWave` Interface:** Shadcn + Tailwind + TypeScript obsidian UI featuring WebGL `SiriWave` (`wave` and `fluid-dots` shaders) and clean black-and-white typography.
- **Windows 11 Control:** Open/close/focus/minimize/maximize apps, launch VS Code projects (including `Veronica`) & start dev servers, keyboard/mouse automation, UIA element inspection, authorized screenshot vision analysis, and PDF/file management.
- **Browser & Communication:** Playwright Chrome automation, Gmail/WhatsApp Web/Telegram drafting with mandatory pre-send approval dialogs.
- **Safety & Security:** Command allowlisting, restricted PowerShell validation, confirmation gates for deletes/overwrites/sends, SQLite audit log, secret-redacted logging, and global `"Friday, stop."` emergency stop.

## Setup & Launch

1. Configure API keys in `backend/.env` (see `.env.example`).
2. **Launch as a Native Windows Desktop App:**
   Double-click `Launch_FRIDAY_Desktop.bat`, or build & run the standalone executable:
   ```powershell
   .\build_desktop.ps1
   .\dist\FRIDAY\FRIDAY.exe
   ```
3. **Or run in Dev Mode:**
   ```powershell
   .\start_friday.ps1
   ```
4. **Run tests:**
   ```powershell
   .\backend\venv\Scripts\python.exe -m pytest tests\test_friday_e2e.py -v
   ```
