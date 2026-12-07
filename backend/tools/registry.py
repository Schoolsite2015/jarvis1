from typing import Any

from backend.knowledge.indexer import SearchKnowledgeTool
from backend.tools.base import BaseTool
from backend.tools.builtin.computer_use import (
    BrowserExtractDataTool,
    BrowserInteractTool,
    BrowserNavigateTool,
    CaptureScreenTool,
    ClickElementTool,
    CloseWindowTool,
    FocusWindowTool,
    InspectUIElementsTool,
    TypeTextTool,
)
from backend.tools.builtin.desktop import ConfigureStartupTool, DesktopSettingsTool
from backend.tools.builtin.documents import IndexLibraryDocumentTool, SearchLibraryTextTool
from backend.tools.builtin.files import (
    BulkRenameTool,
    CopyFileTool,
    CreateFolderTool,
    DuplicateFinderTool,
    GenerateDocumentTool,
    MoveFileTool,
    PerformOCRTool,
    ReadDocumentTool,
    SafeDeleteTool,
    ScreenshotTool,
    SearchFilesTool,
)
from backend.tools.builtin.forms import (
    ApplyFormHandoffTool,
    FindFormSourcesTool,
    InspectFormTool,
    PrepareFormHandoffTool,
    ReviseFormReviewTool,
    SaveFormReviewTool,
)
from backend.tools.builtin.personal import (
    ArchiveDocumentTool,
    ArchiveMemoryTool,
    FindDocumentTool,
    RecallMemoryTool,
    RegisterDocumentTool,
    RememberMemoryTool,
    RestoreDocumentTool,
    RestoreMemoryTool,
    UpdateMemoryTool,
)
from backend.tools.builtin.phone import PhoneActionTool
from backend.tools.builtin.receptionist import AvailabilityTool
from backend.tools.builtin.research import (
    DeepResearchTool,
    FetchWebPageTool,
    PageMonitorTool,
    SummarizePageTool,
    WebSearchTool,
    YouTubeTranscriptTool,
)
from backend.tools.builtin.restore import RestoreSnapshotTool
from backend.tools.builtin.system import (
    CurrentTimeTool,
    GetCapabilitiesTool,
    GetWeatherTool,
    ListProcessesTool,
    SystemInfoTool,
)
from backend.tools.builtin.tasks import (
    CreateTaskTool,
    ListTasksTool,
    ScheduleReminderTool,
)
from backend.tools.builtin.windows import (
    ClipboardTool,
    LockScreenTool,
    OpenApplicationTool,
    OpenFolderTool,
    OpenUrlTool,
    ShowNotificationTool,
    SystemVolumeTool,
)


class ToolRegistry:
    """Central registry for discovering, inspecting, and managing tools."""

    def __init__(self) -> None:
        self._tools: dict[str, BaseTool] = {}
        self._register_default_tools()

    def _register_default_tools(self) -> None:
        """Register the baseline tool suite across T0, T1, T2, and T4 tiers."""
        # T0 Tools
        for form_tool in (InspectFormTool(), FindFormSourcesTool(), ReviseFormReviewTool(), SaveFormReviewTool(), PrepareFormHandoffTool(), ApplyFormHandoffTool()):
            self.register(form_tool)
        self.register(SearchLibraryTextTool())
        self.register(IndexLibraryDocumentTool())
        for tool in (RecallMemoryTool(), FindDocumentTool(), RememberMemoryTool(), UpdateMemoryTool(),
                     ArchiveMemoryTool(), RestoreMemoryTool(), RegisterDocumentTool(), ArchiveDocumentTool(), RestoreDocumentTool()):
            self.register(tool)
        self.register(CurrentTimeTool())
        self.register(AvailabilityTool())
        self.register(DesktopSettingsTool())
        self.register(SystemInfoTool())
        self.register(ListProcessesTool())
        self.register(GetCapabilitiesTool(registry_getter=lambda: self))
        self.register(GetWeatherTool())
        self.register(ListTasksTool())
        self.register(SearchFilesTool())
        self.register(ReadDocumentTool())
        self.register(DuplicateFinderTool())
        self.register(SearchKnowledgeTool())
        self.register(WebSearchTool())
        self.register(FetchWebPageTool())
        self.register(SummarizePageTool())
        self.register(YouTubeTranscriptTool())
        self.register(DeepResearchTool())
        self.register(CaptureScreenTool())
        self.register(InspectUIElementsTool())

        # T1 Tools
        self.register(PhoneActionTool())
        self.register(OpenApplicationTool())
        self.register(OpenFolderTool())
        self.register(OpenUrlTool())
        self.register(SystemVolumeTool())
        self.register(ClipboardTool())
        self.register(ShowNotificationTool())
        self.register(LockScreenTool())
        self.register(CreateTaskTool())
        self.register(ScheduleReminderTool())
        self.register(ConfigureStartupTool())
        self.register(ScreenshotTool())
        self.register(PerformOCRTool())
        self.register(FocusWindowTool())
        self.register(BrowserNavigateTool())
        self.register(BrowserExtractDataTool())

        # T2 Tools
        self.register(RestoreSnapshotTool())
        self.register(CreateFolderTool())
        self.register(MoveFileTool())
        self.register(CopyFileTool())
        self.register(BulkRenameTool())
        self.register(GenerateDocumentTool())
        self.register(PageMonitorTool())
        self.register(BrowserInteractTool())
        self.register(ClickElementTool())
        self.register(TypeTextTool())

        # T4 Tools
        self.register(SafeDeleteTool())
        self.register(CloseWindowTool())

    def register(self, tool: BaseTool) -> None:
        """Register a tool in the registry."""
        self._tools[tool.name] = tool

    def get(self, name: str) -> BaseTool | None:
        """Retrieve a tool by name."""
        return self._tools.get(name)

    def list_tools(self) -> list[BaseTool]:
        """Return all registered tools."""
        return list(self._tools.values())

    def get_tools_schema(self) -> list[dict[str, Any]]:
        """Return JSON-schema tools array for Ollama/OpenAI model function calling."""
        schema_list: list[dict[str, Any]] = []
        for tool in self._tools.values():
            if not tool.is_enabled:
                continue
            schema_list.append(
                {
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": f"[{tool.tier.value}] {tool.description}",
                        "parameters": tool.parameters_schema,
                    },
                }
            )
        return schema_list

    def get_capabilities(self) -> list[dict[str, Any]]:
        """Return capabilities table answering 'What can you do?'."""
        return [
            {
                "name": tool.name,
                "tier": tool.tier.value,
                "description": tool.description,
                "enabled": tool.is_enabled,
                "parameters": list(tool.parameters_schema.get("properties", {}).keys()),
            }
            for tool in sorted(self._tools.values(), key=lambda t: (t.tier.value, t.name))
        ]


tool_registry = ToolRegistry()
