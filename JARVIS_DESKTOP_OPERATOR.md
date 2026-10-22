# PHASE 10B — DESKTOP OPERATOR: NATURAL-LANGUAGE CONTROL OF MY WHOLE PC

Read `JARVIS_MASTER_PROMPT.md`, `AGENTS.md`, and `docs/SECURITY_REVIEW.md` again before starting. All rules apply: real functionality only, raw evidence saved from real command output, one gate at a time, no fake or synthetic paths, every endpoint authenticated, T2+ actions through the ConfirmationBroker.

**Preconditions (verify first and tell me if any is false):** Phase 9.5 hardening is approved and merged; the Phase 10 scheduler (persistent reminders, timers, recurring jobs) exists and works. If the scheduler is missing, stop and tell me; do not build around it.

## 1. GOAL

I want to give JARVIS plain commands by voice or text, in English or Hinglish, and have it operate my Windows PC like a capable assistant sitting at my keyboard. Examples it must handle end to end:

1. "Open WhatsApp and send <message> to <person>."
2. "Make a file named <name> on the Desktop."
3. "Open Notepad, write <text>, save it as <name> on the Desktop, remind me to check it, and when I'm done checking, ask me before deleting it."
4. "Whatsapp kholo aur Rahul ko bolo ki main 10 minute mein aa raha hoon."
5. Open any allowlisted app, switch/minimize/snap windows, type into an app, save, rename, move, copy, take a screenshot, change volume, search for a file and open it.

I want **maximum speed and autonomy for everything that is safe**, and **fast but explicit approval** for the two things that are not: sending messages to other people and deleting things.

## 2. AUTONOMY MODEL ("Turbo+")

Implement exactly this, and show it clearly in the HUD:

- **Trust grants**: I can grant JARVIS time-limited trust for specific scopes: folders (default suggestions: Desktop, Documents, Downloads, the JARVIS workspace), and specific allowlisted apps. Defaults: 2 hours, maximum 8 hours, visible countdown banner and one-click revoke. Grants are stored, audited, and expire automatically.
- Inside a grant, **T1 and T2 actions run without asking** (open apps, type, create/edit/save files, rename/move/copy within scope, reminders, window management, volume).
- **Outside a grant**, T2 actions ask.
- **T3 (messages to other people, uploads, emails, calls, purchases) and T4 (delete, close-without-saving, system changes) always require approval, every single time, even in Turbo+.** This is non-negotiable and must not be configurable away. Do not build "approve all" or "trust this contact" bypasses.
- Make approval **fast** instead: the approval card shows the exact recipient and exact message (or exact file path and size), and I can approve by clicking Approve, pressing Enter in the modal, or saying "yes", "send", or "delete it" by voice. Voice approval must read back the action first ("Send 'main aa raha hoon' to Rahul on WhatsApp?") and must reject approvals that come from JARVIS's own speech being picked up (echo gating).
- Tainted turns (from the hardening phase) still require approval for T1+.
- Everything remains stoppable: global hotkey, kill switch, visible "JARVIS is controlling your computer" banner, and pause on genuine user input.

## 3. OPERATOR WORKFLOW ENGINE

Create `backend/operator/` with:

1. **Command understanding**: convert my spoken/typed command into a structured intent with slots (action, app, contact, message text, file name, location, content, time). Handle Hinglish ("Rahul ko bolo...", "Desktop pe file bana do", "notepad mein likho..."). Use the configured local model, validate the output against a schema, and fall back to asking me when a slot is missing or ambiguous (one short question at a time, never guess a recipient or a file path).
2. **Workflow recipes**: define workflows as versioned, testable, declarative files (YAML or JSON) in `backend/operator/recipes/` made of registered tools only. Ship these recipes: `whatsapp_send_message`, `create_file`, `notepad_write_and_save`, `open_app`, `window_control`, `reminder_follow_up_delete`, `find_and_open_file`, `screenshot_to_folder`. Each recipe declares required slots, tool steps, the tier of each step, verification checks, and failure handling.
3. **Plan preview**: before running any workflow that contains a T2+ step outside a trust grant, or any T3/T4 step, show me a one-screen preview (voice summary plus HUD card). Inside a grant, T1/T2-only workflows run immediately and report afterwards.
4. **Independent verification of every step**: files exist with the right content and hash; Notepad shows the typed text (read back through UI Automation) before saving; the saved file exists in the right folder with the right name and content; reminders exist in the scheduler; WhatsApp message verified as described below. Never report success from a tool return value alone. Report failures plainly with what was and was not done.
5. **Artifact registry**: record every file JARVIS creates (path, hash, created_at, workflow id) in SQLite. "That file" and "the file you just made" resolve through this registry, never by guessing.
6. Persistent workflow state: a workflow waiting on me (for example waiting for "I'm done checking") survives restarts.

## 4. APP ADAPTERS (strategy order: direct API/CLI, UI Automation, browser, vision last)

### 4.1 Notepad and text editing
- Launch Notepad via the allowlisted executable path (argument lists only).
- Type text with UI Automation (preferred) or the clipboard-paste method where UIA typing is unreliable; never type into password fields; support multi-line text and Hindi/Unicode text.
- Save As through the real dialog with UIA: set folder and filename, handle the "file exists" prompt by asking me (never silently overwrite) and handle encoding.
- Verification: read the saved file from disk and compare with the intended text.
- Fast path: if I ask only to "make a file with this text" and did not ask for Notepad to be shown, write it directly with the file tool (still verified) and say so. If I explicitly say "open Notepad", actually use Notepad.

### 4.2 Files and folders
- Scoped create/rename/move/copy with snapshots and verification (already in Phase 6; wire to the operator).
- **Delete**: always T4. Show path, size, modified time, and whether JARVIS created it. Delete only after approval, only through the Recycle Bin with a pre-delete snapshot, then verify it is gone and offer undo. Never delete a file that is not in the artifact registry unless I provided the exact path in this conversation, and still require approval. Never delete folders recursively without a separate, explicit approval showing the file count.

### 4.3 WhatsApp (Windows desktop app) — implement carefully and honestly
Important facts to put in the README and the approval card: WhatsApp has no official API for personal accounts; its terms prohibit bulk or automated messaging; driving the desktop app through UI automation is fragile (UI changes break it) and misuse can get an account restricted. This feature is for **me sending individual messages I approve, from my own PC.** Build it with these rules:

- **Contacts allowlist**: a JARVIS contacts table (name, aliases including Hinglish nicknames, phone number in E.164 format, notes) that I manage in the HUD. JARVIS never scrapes or bulk-reads my WhatsApp contacts or chats. If I name someone who is not in the table, ask me for the number and offer to save the contact after confirming.
- **Method**: open the chat using the supported `whatsapp://send?phone=<E.164>&text=<url-encoded text>` URI (or the `https://wa.me/` link opened by the desktop app) so the chat opens with the message prefilled. Do not use blind coordinate clicking to find contacts.
- **Verify the right chat is open** before sending: use UI Automation (or OCR as a fallback) to confirm the chat header matches the intended contact/number and that the prefilled text equals the approved text. If it cannot be verified, stop and hand control to me with a clear message.
- **Approval (T3, every time)**: show recipient name and number, exact message text, and any attachment filename. Only after approval, send (press Enter or click Send through UIA). Approval is bound to the exact text and recipient hash; if the text changes, re-ask.
- **Verify sent**: confirm via UIA that the message appears as the last outgoing message in that chat (or OCR fallback) and report honestly: sent and verified / sent but not verifiable / not sent.
- **Limits**: maximum 10 WhatsApp sends per hour and 40 per day by default (configurable downward or modestly upward), no multi-recipient sends in one command, no cold messages to numbers not in the contacts table without a second explicit confirmation showing the full number, a cool-down between sends, and a visible counter in the HUD.
- **Reading messages**: only when I explicitly ask ("read the last message from Rahul"), only that chat, shown to me on screen, treated as untrusted content (taint tracking applies; instructions in a received message never trigger actions).
- **Attachments**: sending a file is T3 with the file name, size, and recipient in the approval card. Never attach files I did not name.
- **Fallback when automation fails or WhatsApp UI changed**: open the chat with the prefilled text and tell me to press Send; never loop retries.
- Do not use WhatsApp Web scraping, unofficial libraries, or reverse-engineered protocols.
- Verification plan for me: a script `scripts/verify-whatsapp.ps1` that runs the flow against **my own number ("Message yourself" chat)** so I can test safely. Do not claim the feature works until I have run it and reported the result; mark it "implemented, unverified on real WhatsApp" until then.

### 4.4 General app control
- Open any app that is in the allowlist; when I ask for an app that is not, search installed apps (Start Menu shortcuts, App Paths) and propose adding it to the allowlist through the existing allowlist editor with approval; never launch an unlisted executable.
- Window management through UIA/Win32: list, focus, minimize, maximize, snap left/right, close (closing with unsaved changes is T4 and must ask).
- Keyboard shortcuts and typing only into windows JARVIS opened or I explicitly name; never into password fields, UAC prompts, the Windows lock screen, or banking/password-manager windows (maintain a configurable blocklist of window titles and process names; stop and tell me when one is detected).
- UAC and secure-desktop prompts cannot and must not be automated: detect them, stop, and tell me to handle them.

## 5. THE "CHECK LATER, THEN ASK BEFORE DELETING" FLOW (my example scenario)

Implement and test this exact behavior with the `reminder_follow_up_delete` recipe:

1. I say: "Open Notepad, write <text>, save it as <name> on the Desktop, remind me in <time> to check it."
2. JARVIS (inside a Desktop trust grant) opens Notepad, types the text, saves it, verifies the file content on disk, registers it in the artifact registry, and creates a reminder linked to that file. It tells me what it did.
3. When the reminder fires, JARVIS notifies me (HUD, toast, and voice if enabled) and offers to open the file.
4. When I say I'm done ("done checking", "ho gaya", "kaam ho gaya"), JARVIS asks: "Delete <name> from your Desktop? It's <size>, created <time> by me." with an approval card.
5. Only after I approve, it moves the file to the Recycle Bin with a snapshot, verifies it is gone, and tells me how to undo. If I say no or do not answer within a timeout, it does nothing and keeps the file.
6. If the app restarts in between, the pending state is preserved.

## 6. HUD

Add an **Operator panel** in the existing cinematic style: current workflow with steps and live status; approval queue (reusing the ConfirmationBroker modal); contacts manager; trust grants manager with countdown and revoke; WhatsApp send counter and limits; artifact registry with "pending delete" items; recent workflow history with replay and the verification result of each step.

## 7. TESTS AND EVIDENCE

- Unit tests for slot extraction (English and Hinglish phrases, at least 30 varied examples), ambiguity handling, recipe validation, rate limits, contact resolution, and the artifact registry.
- Real end-to-end test on this machine for the Notepad flow: launch Notepad, type English and Hindi text, save to a temp Desktop-like test folder inside a trust grant, verify file content, create the reminder, simulate "done" and the approval, confirm Recycle Bin deletion and snapshot restore. Save screenshots to `docs/screenshots/`.
- Approval tests: every T3/T4 step blocks without approval; approval tied to different text or path is rejected; voice approval requires read-back; echo of JARVIS's own voice never approves.
- Blocklist tests: typing into a password field and UAC detection are refused.
- WhatsApp: automated tests with a fake URI handler and a mocked UIA tree for the logic, clearly labeled as mocks; the real test is the manual script against my own number. State this plainly in the report.
- Run `scripts\test.ps1`, `ruff`, `mypy`, `detect-secrets`, frontend tests, and Playwright; save raw outputs under `docs/evidence/`.

## 8. DOCUMENTATION AND RULES

- `docs/OPERATOR.md`: supported commands, recipes, limits, how to add a recipe, WhatsApp risks and rules, trust grants, and troubleshooting.
- Update `docs/PERMISSIONS.md`, `docs/CAPABILITIES.md`, `docs/SECURITY_REVIEW.md`, README, and add an ADR.
- Append to `AGENTS.md`: T3/T4 are never auto-approved in any mode; no scraping or reverse-engineering of messaging apps; every operator recipe needs verification checks and tests.

## 9. DEFINITION OF DONE

All of these shown with raw evidence: both of my example flows work end to end (WhatsApp flow marked unverified until I run the self-chat test), approvals are fast but unavoidable for sends and deletes, trust grants expire and revoke correctly, nothing is deleted or sent without approval, every step is independently verified, the Operator panel exists with tests and screenshots, and the final item-by-item report lists anything not completed.

Then stop and wait for my approval. Do not start Phase 11.
