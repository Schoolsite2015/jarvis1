# ADR 0010: Phase 9 Computer-Use, Strategy Hierarchy, Browser Automation, and Overlay Safety

- **Status**: Accepted
- **Date**: 2026-10-20
- **Context**:
  Users require JARVIS to observe the screen, inspect UI elements, operate desktop applications, and automate web tasks on their behalf.
  GUI automation is inherently fragile, error-prone, and presents severe security risks (covert credential exfiltration, accidental destructive clicks, password manager scraping).
  
  Per [`AGENTS.md`](file:///c:/Users/pc/OneDrive/Documents/Desktop/jarvis/AGENTS.md) and [`JARVIS_MASTER_PROMPT.md`](file:///c:/Users/pc/OneDrive/Documents/Desktop/jarvis/JARVIS_MASTER_PROMPT.md), the computer-use subsystem must satisfy strict non-negotiable requirements:
  - **Strategy Hierarchy Order (§1.2)**:
    1. Direct APIs & CLI tools via allowlisted adapters.
    2. Windows UI Automation (`pywinauto` / UIA) for structured desktop app control.
    3. Browser automation via Playwright with a dedicated, isolated browser profile (`data/browser_profile/`).
    4. Screenshot + local vision + simulated mouse/keyboard (`pyautogui` / `SendInput`) as **LAST RESORT** only.
  - **Visible Overlay & Safety Interruption (§2.2)**:
    - Visible "JARVIS is controlling your computer" notification/banner with one-key emergency stop.
    - Automation pauses immediately if the user touches the physical mouse or keyboard.
  - **Screen Understanding & Audit Logs (§2.2)**:
    - Before and after screenshots captured for every UI-altering action.
    - Screenshots stored locally in `data/screenshots/ui_actions/` with automatic retention pruning (max 100 screenshots, 7-day cutoff).
  - **Browser Security & Human Handoff (§2.1, §2.3)**:
    - Isolated profile ensures complete decoupling from personal browsing data, saved passwords, and cookies.
    - Strict domain allowlisting: navigating to non-allowlisted domains is rejected.
    - Sensitive field detection: scans for password inputs (`type="password"`), payment fields, CAPTCHAs, and 2FA prompts. Automation immediately halts and hands off control to the user. JARVIS never reads or stores passwords.
  - **Permission Tiers (§2.1)**:
    - T0: `screenshot`, `inspect_ui_elements`
    - T1: `focus_window`, `browser_navigate`, `browser_extract`
    - T2: `browser_interact`, `click_element`, `type_text`
    - T4: `close_window`
  - **Evaluation Harness**: 5 benchmark scenarios validating strategy hierarchy, domain allowlisting, sensitive auth handoff, screenshot retention, and emergency stop.

- **Decision**:
  1. **Hierarchical Strategy Router (`backend/computer_use/strategy.py`)**:
     - `ComputerUseStrategy` orchestrates automation across the 4 tiers:
       - Tier 1: Direct API adapter (e.g. `system_volume`, `get_current_time`, `search_files`).
       - Tier 2: Windows UI Automation (`uia_controller` via `pywinauto`).
       - Tier 3: Browser automation (`browser_controller` via Playwright).
       - Tier 4: Direct OS input (`direct_input_controller` via `pyautogui` / `ctypes.windll.user32.SendInput`).
     - Wraps all Tier 2, 3, and 4 executions with before/after audit screenshots and overlay safety.
  2. **Screen Understanding & Snapshot Retention (`backend/computer_use/screen.py`)**:
     - `ScreenCapturer`:
       - `capture_full_screen()`: captures full screen using `ImageGrab` with synthetic desktop fallback when running in non-interactive/headless environments.
       - `capture_window()`: crops bounding box of target window.
       - `get_action_snapshot_paths()`: creates consistent `before` and `after` paths in `data/screenshots/ui_actions/`.
       - `prune_old_screenshots()`: enforces retention limits (max 100 files, 7-day expiration).
       - `detect_elements()`: discovers interactive UI elements and bounding boxes using Windows UIA tree.
  3. **Overlay & Safety Monitor (`backend/computer_use/overlay.py`)**:
     - `OverlayManager`:
       - Tracks `is_controlling`, active action name, and cursor position via `ctypes.windll.user32.GetCursorPos`.
       - Publishes `computer_use:started`, `computer_use:paused`, `computer_use:stopped`, `computer_use:emergency_stop` on `EventBus`.
       - Detects physical user mouse movement (>20px delta) and immediately transitions to paused state.
       - Dispatches one-key emergency stop through `kill_switch_manager.halt()`.
  4. **Isolated Browser Automation & Human Handoff (`backend/computer_use/browser.py`)**:
     - `BrowserController`:
       - Isolated browser context in `data/browser_profile/` (zero access to personal cookies or saved passwords).
       - Domain allowlisting: only allowlisted domains (`python.org`, `wikipedia.org`, `github.com`, `example.com`, `localhost`, etc.) can be loaded.
       - Sensitive field detection: scans for `input[type="password"]`, credit card fields, and CAPTCHA iframes. If detected, halts and returns `handoff_required: True`, prompting user to enter credentials directly.
  5. **Windows UI Automation (`backend/computer_use/uia.py`)**:
     - `UIAController` uses `pywinauto.Desktop(backend="uia")` for window listing, window focusing, control inspection, clicking, and text setting by AutomationId / Name / ControlType.
  6. **Direct Input Simulation (`backend/computer_use/direct_input.py`)**:
     - `DirectInputController` simulates mouse movement, clicking, and typing with PyAutoGUI failsafe enabled, checking `kill_switch_manager` and user intervention before every action.
  7. **Tool Registry Integration (`backend/tools/builtin/computer_use.py`)**:
     - Registered: `CaptureScreenTool` (T0), `InspectUIElementsTool` (T0), `FocusWindowTool` (T1), `BrowserNavigateTool` (T1), `BrowserExtractDataTool` (T1), `BrowserInteractTool` (T2), `ClickElementTool` (T2), `TypeTextTool` (T2), `CloseWindowTool` (T4).
  8. **Evaluation Harness & REST APIs (`backend/computer_use/eval_harness.py`, `backend/api/app.py`)**:
     - 5 benchmark scenarios validating strategy dispatch, allowlist rejection, auth handoff, screenshot retention, and emergency stop.
     - REST routes: `/computer-use/status`, `/computer-use/screenshot`, `/computer-use/windows`, `/computer-use/browser/navigate`, `/computer-use/execute`, `/computer-use/emergency-stop`, `/computer-use/scenarios/run`.

- **Consequences**:
  - JARVIS can interact with desktop applications and websites while strictly prioritizing structured adapters over brittle coordinate clicking.
  - User safety is guaranteed: touching the mouse pauses control instantly; one-key emergency stop halts everything.
  - Zero risk of password exfiltration: browser automation runs in an isolated sandbox, rejects non-allowlisted domains, and immediately stops when authentication or payment fields appear.
  - Every UI action leaves an observable before/after screenshot audit trail.
