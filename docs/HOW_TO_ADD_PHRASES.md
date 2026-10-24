# How to Add Phrases to Desktop Operator Evaluation

## 1. Independence and Authorship Disclosure

> [!IMPORTANT]
> **Authorship & Independence Notice**: The 40 baseline phrases currently present in [`docs/operator_test_phrases.json`](file:///c:/Users/pc/OneDrive/Documents/Desktop/jarvis/docs/operator_test_phrases.json) (20 development and 20 held-out) were authored by the AI assistant during Phase 10B.
>
> **They are NOT independent evaluation data.**
>
> To evaluate JARVIS's command understanding without AI training bias, you (the human user) should add your own phrasing reflecting how you naturally speak or type in English, Hinglish, or Roman Hindi.

---

## 2. Where to Add Your Phrases

You can provide your phrases in either of two places:

1. **Option A (Direct in `docs/operator_test_phrases.json`)**:
   Add new entries or replace existing entries in [`docs/operator_test_phrases.json`](file:///c:/Users/pc/OneDrive/Documents/Desktop/jarvis/docs/operator_test_phrases.json). Make sure to set `"source": "user"`.

2. **Option B (Separate file `docs/user_test_phrases.json`)**:
   Create a file named [`docs/user_test_phrases.json`](file:///c:/Users/pc/OneDrive/Documents/Desktop/jarvis/docs/user_test_phrases.json) containing a JSON array of your test phrases. The evaluation harness automatically discovers and loads this file if present.

---

## 3. Phrase Entry Schema

Each phrase object must follow this JSON schema:

```json
{
  "id": 101,
  "phrase": "Mummy ko WhatsApp message bhejo dinner ready hai",
  "language": "Hinglish",
  "source": "user",
  "split": "user",
  "expected": {
    "action": "whatsapp_send",
    "contact": "Mummy",
    "message": "dinner ready hai"
  }
}
```

### Supported Actions & Expected Slots

| Action (`expected.action`) | Expected Slots | Example Expected Object |
|---|---|---|
| `whatsapp_send` | `contact`, `message` | `{"action": "whatsapp_send", "contact": "Rahul", "message": "Kal milte hain"}` |
| `create_file` | `file_name`, `folder` (opt: `content`) | `{"action": "create_file", "file_name": "todo.txt", "folder": "Desktop", "content": "buy milk"}` |
| `notepad_write_save` | `app`, `file_name`, `folder`, `content` | `{"action": "notepad_write_save", "app": "Notepad", "file_name": "notes.txt", "folder": "Desktop", "content": "Meeting at 5"}` |
| `reminder_follow_up_delete` | `file_name`, `folder`, `time_expr` (opt: `content`) | `{"action": "reminder_follow_up_delete", "file_name": "memo.txt", "folder": "Desktop", "time_expr": "10 minutes"}` |
| `window_control` | `window_action` (`minimize`, `maximize`, `snap_left`, `snap_right`, `close`), (opt: `app`) | `{"action": "window_control", "app": "Chrome", "window_action": "snap_right"}` |
| `open_app` | `app` | `{"action": "open_app", "app": "Calculator"}` |
| `screenshot_to_folder` | `folder` | `{"action": "screenshot_to_folder", "folder": "Desktop"}` |
| `find_and_open_file` | `file_name` | `{"action": "find_and_open_file", "file_name": "report.pdf"}` |
| `jarvis_browser_youtube` | `content` | `{"action": "jarvis_browser_youtube", "content": "lofi beats"}` |
| `web_search` | `content`, `app` | `{"action": "web_search", "content": "python docs", "app": "Chrome"}` |
| `open_browser_url` | `url`, `app` | `{"action": "open_browser_url", "url": "https://github.com", "app": "Chrome"}` |

---

## 4. Running Evaluation

Execute the evaluation harness at any time:

```powershell
.\.venv\Scripts\python.exe scripts\eval-operator-slots.py
```

The script will:
1. Print the Authorship & Independence Disclosure.
2. Evaluate rules-only, rules+llama3.2:3b, and rules+qwen2.5:3b.
3. Report metrics broken down by:
   - `DEVELOPMENT` (agent baseline)
   - `HELD-OUT` (agent baseline)
   - `USER` (your independent phrases)
4. Save raw evidence directly to `docs\evidence\phase-10b-fix3-eval-slots.txt`.
