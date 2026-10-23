"""Parametrized tests for Notepad content, file name, and folder slot extraction.

Validates that content cleanly terminates before save/name/location clauses
in English, Hinglish, and Roman Hindi, including commas and quoted strings.
"""

import pytest

from backend.operator.models import OperatorAction
from backend.operator.slots import extract_slots

TEST_CASES = [
    # 1. Base English comma syntax
    ("Open Notepad, write hello, save as test1.txt on Desktop", "hello", "test1.txt", "Desktop"),
    # 2. English quoted text with internal comma
    (
        'Open Notepad, write "Hello World, how are you?", save as greeting.txt on Desktop',
        "Hello World, how are you?",
        "greeting.txt",
        "Desktop",
    ),
    # 3. Hinglish standard clause
    (
        "Notepad kholo, usme likho Kal meeting hai, aur test1.txt naam se desktop pe save karo",
        "Kal meeting hai",
        "test1.txt",
        "Desktop",
    ),
    # 4. Roman Hindi "notepad mein ... likho"
    (
        "notepad mein hello likho aur test1.txt naam se desktop pe save karo",
        "hello",
        "test1.txt",
        "Desktop",
    ),
    # 5. English "type ... and save it as ... in Documents"
    (
        "Open Notepad, type urgent note, and save it as note.txt in Documents",
        "urgent note",
        "note.txt",
        "Documents",
    ),
    # 6. English single-quoted string
    (
        "Write 'Meeting notes from today' in notepad and save to desktop as notes.txt",
        "Meeting notes from today",
        "notes.txt",
        "Desktop",
    ),
    # 7. Hinglish "Open karo aur usme likho"
    (
        "Notepad open karo aur usme likho Project Plan v1, save as plan.txt on Desktop",
        "Project Plan v1",
        "plan.txt",
        "Desktop",
    ),
    # 8. Unquoted commas inside content payload
    (
        "In Notepad, write Buy milk, eggs, bread, save it as grocery.txt on Desktop",
        "Buy milk, eggs, bread",
        "grocery.txt",
        "Desktop",
    ),
    # 9. Hindi "aaj ka kaam done"
    (
        "notepad me likho Aaj ka kaam done, desktop pe report.txt save karo",
        "Aaj ka kaam done",
        "report.txt",
        "Desktop",
    ),
    # 10. "named test2.txt"
    (
        "Open Notepad, write simple text, save on Desktop named test2.txt",
        "simple text",
        "test2.txt",
        "Desktop",
    ),
    # 11. Hindi "likh do ... aur file save karo"
    (
        "notepad mein likh do Sab theek hai, aur file save karo notes.txt Desktop pe",
        "Sab theek hai",
        "notes.txt",
        "Desktop",
    ),
    # 12. Quoted comma list
    (
        "Write 'item1, item2, item3' in notepad and save as list.txt on Desktop",
        "item1, item2, item3",
        "list.txt",
        "Desktop",
    ),
    # 13. "save it to Desktop as"
    (
        "Open Notepad, write Final Draft, save it to Desktop as draft.txt",
        "Final Draft",
        "draft.txt",
        "Desktop",
    ),
    # 14. Hindi "hello.txt banao"
    (
        "Notepad kholo, likho Namaste World, Desktop pe hello.txt banao",
        "Namaste World",
        "hello.txt",
        "Desktop",
    ),
    # 15. Quoted with colon and numbers
    (
        "notepad me 'Secret Password: 1234' likho aur credentials.txt naam se Documents me save karo",
        "Secret Password: 1234",
        "credentials.txt",
        "Documents",
    ),
    # 16. ".log" extension
    (
        "Open Notepad, write test content, save as output.log on Desktop",
        "test content",
        "output.log",
        "Desktop",
    ),
    # 17. "type ... in notepad and save it as"
    (
        "type Hello from JARVIS in notepad and save it as jarvis.txt on Desktop",
        "Hello from JARVIS",
        "jarvis.txt",
        "Desktop",
    ),
    # 18. Roman Hindi time expression in text
    (
        "Notepad mein likho Subah 7 baje uthna hai aur Desktop pe reminder.txt save karo",
        "Subah 7 baje uthna hai",
        "reminder.txt",
        "Desktop",
    ),
    # 19. Comma-separated thoughts in Documents
    (
        "Write Quick notes, thoughts, and ideas in Notepad and save as ideas.txt in Documents",
        "Quick notes, thoughts, and ideas",
        "ideas.txt",
        "Documents",
    ),
    # 20. Exclamation mark in content
    (
        "Notepad open karo, likh do All tasks completed!, save as summary.txt on Desktop",
        "All tasks completed!",
        "summary.txt",
        "Desktop",
    ),
    # 21. Quoted greek symbols
    (
        "In notepad type 'Alpha, Beta, Gamma' and save as greek.txt on Desktop",
        "Alpha, Beta, Gamma",
        "greek.txt",
        "Desktop",
    ),
    # 22. Roman Hindi holiday notice
    (
        "notepad mein likho Kal chutti hai aur holiday.txt naam se Desktop pe save karo",
        "Kal chutti hai",
        "holiday.txt",
        "Desktop",
    ),
    # 23. Sentence with "of document"
    (
        "Open notepad and write First line of document, save as doc.txt on Desktop",
        "First line of document",
        "doc.txt",
        "Desktop",
    ),
    # 24. "save to Desktop as meet.txt"
    (
        "notepad kholo, usme likho Meeting at 5pm, save to Desktop as meet.txt",
        "Meeting at 5pm",
        "meet.txt",
        "Desktop",
    ),
    # 25. Quoted quote
    (
        "Open Notepad, write 'Quote: Simplicity is key', save as quote.txt on Desktop",
        "Quote: Simplicity is key",
        "quote.txt",
        "Desktop",
    ),
    # 26. Short single word content with Hindi name syntax
    (
        "Notepad me test likho aur test1.txt naam se desktop pe save karo",
        "test",
        "test1.txt",
        "Desktop",
    ),
]


@pytest.mark.parametrize("prompt,expected_content,expected_file,expected_folder", TEST_CASES)
def test_notepad_content_boundary_parsing(
    prompt: str,
    expected_content: str,
    expected_file: str,
    expected_folder: str,
) -> None:
    slots = extract_slots(prompt)
    assert slots.action == OperatorAction.NOTEPAD_WRITE_SAVE, f"Failed action for: {prompt}"
    assert slots.file_name == expected_file, (
        f"Failed file_name for: {prompt} (got '{slots.file_name}', expected '{expected_file}')"
    )
    assert slots.folder == expected_folder, (
        f"Failed folder for: {prompt} (got '{slots.folder}', expected '{expected_folder}')"
    )
    assert slots.content == expected_content, (
        f"Content bug reproduced for: {prompt} (got '{slots.content}', expected '{expected_content}')"
    )
