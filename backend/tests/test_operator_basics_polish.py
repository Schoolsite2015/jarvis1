"""Tests for Operator Pass 4 basic slot and intent extraction.

Verifies deterministic rules handle common English and Hinglish phrases
without calling the LLM.
"""

import pytest

from backend.operator.models import OperatorAction
from backend.operator.slots import extract_slots


@pytest.mark.parametrize(
    "phrase,expected_app",
    [
        ("Calculator kholo", "Calculator"),
        ("calculator open karo", "Calculator"),
        ("Paint kholo", "Paint"),
        ("Open Calculator", "Calculator"),
        ("Launch Paint application", "Paint"),
        ("Chrome open karo", "Chrome"),
        ("Spotify kholo", "Spotify"),
        ("VLC media player chalu karo", "Vlc"),
    ],
)
def test_app_open_rules(phrase: str, expected_app: str) -> None:
    res = extract_slots(phrase)
    assert res.action == OperatorAction.OPEN_APP
    assert (res.app or "").lower() == expected_app.lower()


@pytest.mark.parametrize(
    "phrase,expected_app,expected_window_action",
    [
        ("Snap Chrome to right", "Chrome", "snap_right"),
        ("Snap Notepad to the left half of the screen", "Notepad", "snap_left"),
        ("Notepad ko right side snap karo", "Notepad", "snap_right"),
        ("Active window ko close karo", None, "close"),
        ("Current active window ko band karo", None, "close"),
        ("Minimize the active window", None, "minimize"),
        ("Notepad khidki ko poora bada karo", "Notepad", "maximize"),
    ],
)
def test_window_control_rules(
    phrase: str, expected_app: str | None, expected_window_action: str
) -> None:
    res = extract_slots(phrase)
    assert res.action == OperatorAction.WINDOW_CONTROL
    assert res.window_action == expected_window_action
    if expected_app is not None:
        assert (res.app or "").lower() == expected_app.lower()


@pytest.mark.parametrize(
    "phrase,expected_contact,expected_message",
    [
        ("Rahul ko whatsapp message bhejo kal meeting hai", "Rahul", "kal meeting hai"),
        ("Deepak ko whatsapp karo kal sham milte hain", "Deepak", "kal sham milte hain"),
        ("Mummy ko WhatsApp par sandesh bhejo main ghar aa gaya hoon", "Mummy", "main ghar aa gaya hoon"),
        ("WhatsApp pe Priya ko bolo class 3 baje shuru hogi", "Priya", "class 3 baje shuru hogi"),
        ("WhatsApp Rohan ko likho assignments submit kar diye", "Rohan", "assignments submit kar diye"),
        ("Send message to +919876543210: Hello Sir please check email", "+919876543210", "Hello Sir please check email"),
        ("Send WhatsApp message to +12025550192: Code is 482910", "+12025550192", "Code is 482910"),
        ("WhatsApp Amit text will reach in 10 minutes", "Amit", "will reach in 10 minutes"),
        ("Send WhatsApp message to Rahul saying I am on my way", "Rahul", "I am on my way"),
    ],
)
def test_whatsapp_rules(phrase: str, expected_contact: str, expected_message: str) -> None:
    res = extract_slots(phrase)
    assert res.action == OperatorAction.WHATSAPP_SEND
    assert res.contact is not None
    assert res.contact.lower().strip() == expected_contact.lower().strip()
    assert res.message is not None
    assert res.message.lower().strip() == expected_message.lower().strip()


@pytest.mark.parametrize(
    "phrase,expected_file,expected_folder,expected_content",
    [
        ("Open Notepad, write Quick Todo, save as todo.txt on Desktop", "todo.txt", "Desktop", "Quick Todo"),
        ("notepad mein hello likho aur test1.txt naam se desktop pe save karo", "test1.txt", "Desktop", "hello"),
        ("Notepad kholo, usme likho Kal lab test hai, aur Desktop pe notes.txt save karo", "notes.txt", "Desktop", "Kal lab test hai"),
        ("Open Notepad and type Aaj ka din shubh hai, save as greeting.txt on Desktop", "greeting.txt", "Desktop", "Aaj ka din shubh hai"),
        ("Launch Notepad, type Sprint Retrospective Notes, save as retro.txt on Desktop", "retro.txt", "Desktop", "Sprint Retrospective Notes"),
    ],
)
def test_notepad_write_save_rules(
    phrase: str, expected_file: str, expected_folder: str, expected_content: str
) -> None:
    res = extract_slots(phrase)
    assert res.action == OperatorAction.NOTEPAD_WRITE_SAVE
    assert (res.file_name or "").lower() == expected_file.lower()
    assert (res.folder or "").lower() == expected_folder.lower()
    assert (res.content or "").strip().lower() == expected_content.strip().lower()


@pytest.mark.parametrize(
    "phrase,expected_file,expected_time",
    [
        ("Desktop pe reminder.txt banao aur 5 minute baad remind karo dekhne ke liye", "reminder.txt", "5 minute"),
        ("Desktop par temp_notes.txt likho jisme ho Physics Formulas, 20 minute baad dekhna hai", "temp_notes.txt", "20 minute"),
        ("Make scratchpad.txt on Desktop with content Review math, check it in 15 minutes", "scratchpad.txt", "15 minutes"),
        ("Open Notepad, write hello, save it as notes.txt on the Desktop, remind me in 10 minutes to check it", "notes.txt", "10 minutes"),
    ],
)
def test_reminder_follow_up_rules(phrase: str, expected_file: str, expected_time: str) -> None:
    res = extract_slots(phrase)
    assert res.action == OperatorAction.REMINDER_FOLLOW_UP_DELETE
    assert (res.file_name or "").lower() == expected_file.lower()
    assert expected_time.split()[0] in (res.time_expr or "")
