import "@testing-library/jest-dom";
import { vi } from "vitest";

// Unit tests must never contact a running personal assistant or mutate live data.
vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("Network is disabled in unit tests")));
