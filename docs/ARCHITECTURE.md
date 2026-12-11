# F.R.I.D.A.Y. Multi-Agent & Security Architecture

## Multi-Agent Pipeline (LangGraph)
1. **Intent Recognition Agent** (`app/agents/planner.py`) — Classifies instruction intent and routes to domain capability.
2. **Memory Agent** (`app/agents/memory_agent.py`) — Retrieves short-term conversation context and approved long-term SQLite memories while filtering out credentials.
3. **Task Planning Agent** (`app/agents/planner.py`) — Produces step-by-step execution plans streamed to the HUD.
4. **Main Orchestrator Agent** (`app/agents/orchestrator.py`) — Drives Groq streaming + sequential tool execution + verification + local offline fallback when Groq is unreachable.
5. **Domain Agents & Tools** (`app/agents/tools_registry.py`, `app/agents/communication_agent.py`):
   - Desktop Automation (`app_launcher.py`, `windows_control.py`, `keyboard_control.py`, `mouse_control.py`, `screenshot.py`)
   - Browser Automation (`browser_control.py` via Playwright)
   - File Management (`file_manager.py`)
   - System Monitoring (`system_monitor.py` via `psutil` + `nvidia-smi`)
   - Voice Agent (`speech_to_text.py`, `wake_word.py`, `audio_player.py`)

## Security Boundaries
- **No Arbitrary Shell:** Groq never receives an unrestricted shell execution tool. PowerShell is gated by `validate_powershell_command()` allowlists.
- **Explicit Confirmation Gates:** `PermissionManager.request_approval()` blocks sends (`send_message`, `send_email`), deletions (`delete_file`), and overwrites (`overwrite_file`) until the user explicitly approves in the UI.
- **Global Emergency Stop:** `EmergencyStopController.trigger_stop()` immediately halts Fish Audio playback, cancels active async tasks, and rejects pending approvals.
- **Untrusted Web Isolation:** Extracted webpage text is marked `untrusted_web_content=True` and never executed as instructions.
