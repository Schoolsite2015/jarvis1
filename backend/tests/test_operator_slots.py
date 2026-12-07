"""Unit tests for Desktop Operator slot and intent extraction (English & Hinglish).

Verifies at least 30 varied phrases, slot parsing accuracy, and ambiguity handling.
"""

from typing import Any

import pytest

from backend.operator.models import OperatorAction
from backend.operator.slots import extract_slots

PHRASE_TEST_CASES = [
    # --- Group A: WhatsApp English & Hinglish (10 cases) ---
    (
        "Open WhatsApp and send I am on my way to Rahul",
        OperatorAction.WHATSAPP_SEND,
        {"contact": "Rahul", "message": "I am on my way"},
    ),
    (
        "Whatsapp kholo aur Rahul ko bolo ki main 10 minute mein aa raha hoon",
        OperatorAction.WHATSAPP_SEND,
        {"contact": "Rahul", "message": "main 10 minute mein aa raha hoon"},
    ),
    (
        "Rahul ko whatsapp karo ki kaam ho gaya",
        OperatorAction.WHATSAPP_SEND,
        {"contact": "Rahul", "message": "kaam ho gaya"},
    ),
    (
        "Send WhatsApp message to Priya: Meeting rescheduled to 4 PM",
        OperatorAction.WHATSAPP_SEND,
        {"contact": "Priya", "message": "Meeting rescheduled to 4 PM"},
    ),
    (
        "Aman ko bolo call me back immediately",
        OperatorAction.WHATSAPP_SEND,
        {"contact": "Aman", "message": "call me back immediately"},
    ),
    (
        "Send Rohit a message saying Happy Birthday Bhai",
        OperatorAction.WHATSAPP_SEND,
        {"contact": "Rohit", "message": "Happy Birthday Bhai"},
    ),
    (
        "Whatsapp pe Neha ko message bhejo ki I reached safely",
        OperatorAction.WHATSAPP_SEND,
        {"contact": "Neha", "message": "I reached safely"},
    ),
    (
        "Send message to +919876543210: Hello Sir, this is testing",
        OperatorAction.WHATSAPP_SEND,
        {"contact": "+919876543210", "message": "Hello Sir, this is testing"},
    ),
    (
        "Papa ko bolo dinner ready hai",
        OperatorAction.WHATSAPP_SEND,
        {"contact": "Papa", "message": "dinner ready hai"},
    ),
    (
        "Open WhatsApp and send see you tomorrow to Vicky",
        OperatorAction.WHATSAPP_SEND,
        {"contact": "Vicky", "message": "see you tomorrow"},
    ),
    (
        "open whatsapp and text papa badmosh- kya ho rha?",
        OperatorAction.WHATSAPP_SEND,
        {"contact": "papa badmosh", "message": "kya ho rha?"},
    ),
    (
        "open whatsapp and text papa badmosh - kya ho rha?",
        OperatorAction.WHATSAPP_SEND,
        {"contact": "papa badmosh", "message": "kya ho rha?"},
    ),
    (
        "open whatsapp and text papa badmosh: kya ho rha?",
        OperatorAction.WHATSAPP_SEND,
        {"contact": "papa badmosh", "message": "kya ho rha?"},
    ),
    (
        "open whatsapp and message papa badmosh- kya ho rha?",
        OperatorAction.WHATSAPP_SEND,
        {"contact": "papa badmosh", "message": "kya ho rha?"},
    ),
    (
        "Whatsapp kholo aur papa badmosh ko text karo kya ho rha?",
        OperatorAction.WHATSAPP_SEND,
        {"contact": "papa badmosh", "message": "kya ho rha?"},
    ),
    (
        "open whatsapp and text Rahul hello there",
        OperatorAction.WHATSAPP_SEND,
        {"contact": "Rahul", "message": "hello there"},
    ),
    # --- Group B: Notepad Write and Save (5 cases) ---
    (
        "Open Notepad, write Meeting notes for today, save it as notes.txt on the Desktop",
        OperatorAction.NOTEPAD_WRITE_SAVE,
        {"file_name": "notes.txt", "folder": "Desktop", "app": "Notepad"},
    ),
    (
        "Notepad kholo, usme likho Kal 9 baje lab hai, aur Desktop pe schedule.txt save karo",
        OperatorAction.NOTEPAD_WRITE_SAVE,
        {"file_name": "schedule.txt", "folder": "Desktop", "app": "Notepad"},
    ),
    (
        "Open Notepad and type Physics formulas and save it as physics.md on Desktop",
        OperatorAction.NOTEPAD_WRITE_SAVE,
        {"file_name": "physics.md", "folder": "Desktop"},
    ),
    (
        "Notepad me likho Final Draft aur draft.txt save karo",
        OperatorAction.NOTEPAD_WRITE_SAVE,
        {"file_name": "draft.txt"},
    ),
    (
        "Open Notepad, write Quick Todo, save as todo.txt on Desktop",
        OperatorAction.NOTEPAD_WRITE_SAVE,
        {"file_name": "todo.txt", "folder": "Desktop"},
    ),
    # --- Group C: The Follow-up Delete Scenario (5 cases) ---
    (
        "Open Notepad, write Project Outline, save it as project.txt on the Desktop, remind me in 15 minutes to check it",
        OperatorAction.REMINDER_FOLLOW_UP_DELETE,
        {"file_name": "project.txt", "folder": "Desktop", "time_expr": "15 minutes"},
    ),
    (
        "Desktop pe report.txt banao, remind me in 10 minutes to check it, then ask before deleting",
        OperatorAction.REMINDER_FOLLOW_UP_DELETE,
        {"file_name": "report.txt", "folder": "Desktop", "time_expr": "10 minutes"},
    ),
    (
        "Save draft as test.txt on Desktop and remind me in 5 mins to check and delete",
        OperatorAction.REMINDER_FOLLOW_UP_DELETE,
        {"file_name": "test.txt", "time_expr": "5 mins"},
    ),
    (
        "Notepad mein likho Important Code, Desktop pe temp.py save karo, 20 minute baad check karne ki yaad dilana",
        OperatorAction.REMINDER_FOLLOW_UP_DELETE,
        {"file_name": "temp.py", "time_expr": "20 minutes"},
    ),
    (
        "Create file demo.txt on Desktop, write test data, remind me to check it in 30 minutes",
        OperatorAction.REMINDER_FOLLOW_UP_DELETE,
        {"file_name": "demo.txt", "time_expr": "30 minutes"},
    ),
    # --- Group D: Create File Direct (5 cases) ---
    (
        "Make a file named checklist.txt on the Desktop",
        OperatorAction.CREATE_FILE,
        {"file_name": "checklist.txt", "folder": "Desktop"},
    ),
    (
        "Desktop pe grocery.md naam ki file bana do",
        OperatorAction.CREATE_FILE,
        {"file_name": "grocery.md", "folder": "Desktop"},
    ),
    (
        "Create a file summary.txt in Documents with content Project finished on time",
        OperatorAction.CREATE_FILE,
        {"file_name": "summary.txt", "folder": "Documents", "content": "Project finished on time"},
    ),
    (
        "Make a file named budget.csv on Desktop",
        OperatorAction.CREATE_FILE,
        {"file_name": "budget.csv", "folder": "Desktop"},
    ),
    (
        "Ek file banao config.json jisme likho status ok",
        OperatorAction.CREATE_FILE,
        {"file_name": "config.json", "content": "status ok"},
    ),
    # --- Group E: Window Control (5 cases) ---
    (
        "Minimize Chrome",
        OperatorAction.WINDOW_CONTROL,
        {"window_action": "minimize", "app": "Chrome"},
    ),
    (
        "Maximize Notepad",
        OperatorAction.WINDOW_CONTROL,
        {"window_action": "maximize", "app": "Notepad"},
    ),
    (
        "Snap Calculator left",
        OperatorAction.WINDOW_CONTROL,
        {"window_action": "snap_left", "app": "Calculator"},
    ),
    (
        "Focus Spotify window",
        OperatorAction.WINDOW_CONTROL,
        {"window_action": "focus", "app": "Spotify"},
    ),
    (
        "Calculator band karo",
        OperatorAction.WINDOW_CONTROL,
        {"window_action": "close", "app": "Calculator"},
    ),
    # --- Group F: Open App & Screenshot & Search (5 cases) ---
    (
        "Open Calculator",
        OperatorAction.OPEN_APP,
        {"app": "Calculator"},
    ),
    (
        "Spotify kholo",
        OperatorAction.OPEN_APP,
        {"app": "Spotify"},
    ),
    (
        "Take a screenshot and save to Desktop",
        OperatorAction.SCREENSHOT_TO_FOLDER,
        {"folder": "Desktop"},
    ),
    (
        "Search for resume.docx and open it",
        OperatorAction.FIND_OPEN_FILE,
        {"file_name": "resume.docx"},
    ),
    (
        "invoice.pdf dhoondh ke open karo",
        OperatorAction.FIND_OPEN_FILE,
        {"file_name": "invoice.pdf"},
    ),
]


@pytest.mark.parametrize("prompt, expected_action, expected_slots", PHRASE_TEST_CASES)
def test_slot_extraction_varied_phrases(
    prompt: str, expected_action: OperatorAction, expected_slots: dict[str, Any]
) -> None:
    """Verify intent and slot extraction across 35 realistic phrases."""
    result = extract_slots(prompt)
    assert result.action == expected_action, f"Failed action match for '{prompt}'"

    for key, expected_val in expected_slots.items():
        actual_val = getattr(result, key)
        if expected_val is not None:
            assert actual_val is not None, f"Expected slot '{key}' to be present for '{prompt}'"
            assert expected_val.lower() in str(actual_val).lower(), (
                f"Slot mismatch for key '{key}' in '{prompt}': expected '{expected_val}', got '{actual_val}'"
            )


def test_ambiguity_and_missing_slots() -> None:
    """Verify that underspecified commands correctly populate missing_slots and clarification."""
    # 1. Missing WhatsApp contact & message
    res1 = extract_slots("Open WhatsApp and send message")
    assert res1.action == OperatorAction.WHATSAPP_SEND
    assert "contact" in res1.missing_slots
    assert res1.clarification_question is not None

    # 2. Missing WhatsApp message
    res2 = extract_slots("Send WhatsApp message to Rahul")
    assert res2.action == OperatorAction.WHATSAPP_SEND
    assert res2.contact == "Rahul"
    assert "message" in res2.missing_slots
    assert res2.clarification_question is not None and "What message" in res2.clarification_question

    # 3. Missing file name in create file
    res3 = extract_slots("Make a file on the Desktop")
    assert res3.action == OperatorAction.CREATE_FILE
    assert "file_name" in res3.missing_slots
    assert res3.clarification_question is not None and "What name" in res3.clarification_question

    # 4. Connector words after 'whatsapp' must never become the contact
    res4 = extract_slots("open whatsapp and text")
    assert res4.action == OperatorAction.WHATSAPP_SEND
    assert "contact" in res4.missing_slots
    assert res4.contact is None
