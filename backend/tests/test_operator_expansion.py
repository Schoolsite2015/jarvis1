"""Tests for Desktop Operator expansion: browser URLs, web search, JARVIS Browser YouTube,
allowlisted apps, volume control, and safety boundary interception.
"""

import pytest
from unittest.mock import MagicMock, patch

from backend.operator.adapters.browser import (
    JarvisBrowserAdapter,
    SENSITIVE_URL_KEYWORDS,
    SENSITIVE_SELECTORS,
)
from backend.operator.engine import operator_engine
from backend.operator.models import OperatorAction
from backend.operator.recipe_loader import get_recipe
from backend.operator.slots import extract_slots
from backend.tools.allowlist import SecurityValidationError


def test_slot_extraction_youtube_expansion() -> None:
    """Verify English and Hinglish YouTube command extraction."""
    # 1. English: search YouTube for X and open first result
    s1 = extract_slots("search YouTube for lofi beats and open the first result")
    assert s1.action == OperatorAction.JARVIS_BROWSER_YOUTUBE
    assert s1.content == "lofi beats"

    # 2. English: open YouTube and play X
    s2 = extract_slots("open YouTube and play Interstellar Theme")
    assert s2.action == OperatorAction.JARVIS_BROWSER_YOUTUBE
    assert s2.content == "Interstellar Theme"

    # 3. Hinglish: youtube pe lofi songs chalao
    s3 = extract_slots("youtube pe lofi songs chalao")
    assert s3.action == OperatorAction.JARVIS_BROWSER_YOUTUBE
    assert s3.content == "lofi songs"

    # 4. Hinglish: youtube kholo aur romantic songs bajao
    s4 = extract_slots("youtube kholo aur romantic songs bajao")
    assert s4.action == OperatorAction.JARVIS_BROWSER_YOUTUBE
    assert s4.content == "romantic songs"


def test_slot_extraction_web_search_and_browser_urls() -> None:
    """Verify web search and allowlisted domain URL extraction."""
    # 1. Search Google for python docs
    s1 = extract_slots("Search Google for python docs")
    assert s1.action == OperatorAction.WEB_SEARCH
    assert s1.content == "python docs"
    assert s1.app == "Chrome"

    # 2. Search DuckDuckGo for quantum computing
    s2 = extract_slots("Search DuckDuckGo for quantum computing")
    assert s2.action == OperatorAction.WEB_SEARCH
    assert s2.content == "quantum computing"

    # 3. Hinglish: google pe weather search karo
    s3 = extract_slots("google pe weather search karo")
    assert s3.action == OperatorAction.WEB_SEARCH
    assert s3.content == "weather"

    # 4. Open URL in Chrome
    s4 = extract_slots("open https://python.org in Chrome")
    assert s4.action == OperatorAction.OPEN_BROWSER_URL
    assert s4.url == "https://python.org"
    assert s4.app == "Chrome"

    # 5. Open URL in Edge
    s5 = extract_slots("open https://github.com in Edge")
    assert s5.action == OperatorAction.OPEN_BROWSER_URL
    assert s5.url == "https://github.com"
    assert s5.app == "Edge"


def test_slot_extraction_apps_and_volume() -> None:
    """Verify allowlisted apps and volume/mute intent extraction."""
    # 1. Open Calculator
    s1 = extract_slots("Open Calculator")
    assert s1.action == OperatorAction.OPEN_APP
    assert s1.app == "Calculator"

    # 2. Open Paint
    s2 = extract_slots("Open Paint")
    assert s2.action == OperatorAction.OPEN_APP
    assert s2.app == "Paint"

    # 3. Open VS Code
    s3 = extract_slots("Open VS Code")
    assert s3.action == OperatorAction.OPEN_APP
    assert s3.app == "VS Code"

    # 4. Close Calculator
    s4 = extract_slots("Close Calculator")
    assert s4.action == OperatorAction.WINDOW_CONTROL
    assert s4.window_action == "close"
    assert s4.app == "Calculator"

    # 5. Volume control: set percentage
    s5 = extract_slots("Set volume to 40%")
    assert s5.action == OperatorAction.SYSTEM_VOLUME
    assert s5.content == "set 40"

    # 6. Volume control: mute
    s6 = extract_slots("Mute volume")
    assert s6.action == OperatorAction.SYSTEM_VOLUME
    assert s6.content == "mute"

    # 7. Volume control: unmute
    s7 = extract_slots("Unmute audio")
    assert s7.action == OperatorAction.SYSTEM_VOLUME
    assert s7.content == "unmute"


def test_browser_adapter_security_and_argument_vectors() -> None:
    """Verify browser launcher uses argument vectors, validates allowlist, and rejects unauthorized targets."""
    adapter = JarvisBrowserAdapter()

    # 1. Allowlisted domain and browser launches via argument vectors
    with patch("subprocess.Popen") as mock_popen:
        mock_proc = MagicMock()
        mock_proc.pid = 4321
        mock_popen.return_value = mock_proc

        res = adapter.open_system_browser_url("https://python.org", browser="chrome")
        assert res["launched"] is True
        assert res["url"] == "https://python.org"
        assert res["pid"] == 4321

        # Assert subprocess was called with argument list [exe, url], NEVER shell=True
        mock_popen.assert_called_once()
        args, kwargs = mock_popen.call_args
        cmd_list = args[0]
        assert isinstance(cmd_list, list)
        assert cmd_list[1] == "https://python.org"
        assert kwargs.get("shell") is not True

    # 2. Non-allowlisted domain is strictly rejected
    with pytest.raises(SecurityValidationError, match="not in the approved domain allowlist"):
        adapter.open_system_browser_url("https://malicious-untrusted-site.com", browser="chrome")

    # 3. Non-allowlisted browser executable is rejected
    with pytest.raises(SecurityValidationError, match="not in the approved security allowlist"):
        adapter.open_system_browser_url("https://python.org", browser="untrusted_browser_xyz")

    # 4. Web search URL generation
    with patch.object(adapter, "open_system_browser_url") as mock_open:
        mock_open.return_value = {"launched": True}
        adapter.web_search("fast inference", search_engine="google", browser="chrome")
        mock_open.assert_called_once()
        call_url = mock_open.call_args[0][0]
        assert "google.com/search?q=fast%20inference" in call_url


def test_jarvis_browser_safety_boundaries_interception() -> None:
    """Verify safety inspector halts immediately upon encountering login, captcha, or payment screens."""
    adapter = JarvisBrowserAdapter()

    # Mock Playwright Page object
    mock_page = MagicMock()

    # 1. Benign YouTube page passes safety inspection
    mock_page.url = "https://www.youtube.com/results?search_query=lofi"
    mock_page.title.return_value = "lofi - YouTube"
    mock_page.query_selector.return_value = None
    assert adapter.check_safety_boundaries(mock_page) is None

    # 2. Login URL triggers safety refusal
    mock_page.url = "https://accounts.google.com/signin/v2/identifier"
    assert adapter.check_safety_boundaries(mock_page) is not None
    assert "accounts.google.com" in adapter.check_safety_boundaries(mock_page)

    # 3. Captcha title triggers safety refusal
    mock_page.url = "https://www.youtube.com"
    mock_page.title.return_value = "Verify you are human - Captcha"
    assert adapter.check_safety_boundaries(mock_page) is not None

    # 4. Password input element triggers safety refusal
    mock_page.title.return_value = "Welcome"
    mock_el = MagicMock()
    mock_el.is_visible.return_value = True

    def query_selector_mock(selector: str):
        if selector == 'input[type="password"]':
            return mock_el
        return None

    mock_page.query_selector.side_effect = query_selector_mock
    assert adapter.check_safety_boundaries(mock_page) is not None
    assert 'input[type="password"]' in adapter.check_safety_boundaries(mock_page)


@pytest.mark.asyncio
async def test_operator_expansion_recipes_and_previews() -> None:
    """Verify recipes exist and plan previews render accurately for expanded actions."""
    # 1. open_browser_url recipe
    recipe_url = get_recipe("open_browser_url")
    assert recipe_url is not None
    assert recipe_url.recipe_name == "open_browser_url"
    assert recipe_url.steps[0].risk_tier == "T1"

    slots_url = extract_slots("open https://github.com in Chrome")
    preview_url = operator_engine._format_plan_preview(recipe_url, slots_url.model_dump())
    assert "https://github.com" in preview_url
    assert "Chrome" in preview_url
    assert "T1" in preview_url

    # 2. jarvis_browser_youtube recipe
    recipe_yt = get_recipe("jarvis_browser_youtube")
    assert recipe_yt is not None
    assert recipe_yt.recipe_name == "jarvis_browser_youtube"

    slots_yt = extract_slots("search YouTube for Beethoven and open the first result")
    preview_yt = operator_engine._format_plan_preview(recipe_yt, slots_yt.model_dump())
    assert "Beethoven" in preview_yt
    assert "JARVIS Browser Session" in preview_yt
    assert "Safety Interceptor" in preview_yt

    # 3. system_volume recipe
    recipe_vol = get_recipe("system_volume")
    assert recipe_vol is not None
    slots_vol = extract_slots("Set volume to 30%")
    preview_vol = operator_engine._format_plan_preview(recipe_vol, slots_vol.model_dump())
    assert "Master Audio Output" in preview_vol
    assert "set 30" in preview_vol
