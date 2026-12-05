import { describe, expect, it } from "vitest";

import {
  DEFAULT_LAUNCHER_PREVIEW_THEME,
  DEFAULT_LAUNCHER_THEME,
  LAUNCHER_PREVIEW_THEMES,
  LAUNCHER_THEMES,
} from "@/lib/launcher-themes";

describe("launcher theme preview presets", () => {
  it("includes the 14 built-in themes requested for the preview", () => {
    expect(LAUNCHER_THEMES.map((theme) => theme.name)).toEqual([
      "OLED Black",
      "Dark Mode",
      "Light Mode",
      "Catppuccin Mocha",
      "Catppuccin Macchiato",
      "Catppuccin Latte",
      "Rose Pine",
      "Rose Pine Dawn",
      "Tokyo Night",
      "Dracula",
      "Nord",
      "Gruvbox Dark",
      "Solarized Dark",
      "Solarized Light",
    ]);
  });

  it("defaults to Dark Mode", () => {
    expect(DEFAULT_LAUNCHER_THEME.name).toBe("Dark Mode");
  });

  it("uses true black for OLED Black", () => {
    expect(LAUNCHER_THEMES[0]?.background).toBe("#000000");
  });

  it("includes the five homepage preview palettes with Obsidian selected by default", () => {
    expect(LAUNCHER_PREVIEW_THEMES.map((theme) => theme.name)).toEqual([
      "Obsidian",
      "Emerald",
      "Nord",
      "AMOLED",
      "Crimson",
    ]);
    expect(DEFAULT_LAUNCHER_PREVIEW_THEME.name).toBe("Obsidian");
  });
});