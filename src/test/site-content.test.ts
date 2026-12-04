import { describe, expect, it } from "vitest";

import {
  FREE_PLAN_FEATURES,
  PERFORMANCE_STATS,
  PLAN_COMPARISON,
  PRO_PLAN_FEATURES,
  PRO_PURCHASE_URL,
  SITE_PRODUCT_NAME,
} from "@/routes/index";

describe("LowCore Client homepage claims", () => {
  it("uses LowCore Client as the product name", () => {
    expect(SITE_PRODUCT_NAME).toBe("LowCore Client");
  });

  it("shows the confirmed footprint and memory figures", () => {
    expect(PERFORMANCE_STATS.map(({ value, label }) => [value, label])).toEqual([
      ["100 MB", "Client footprint"],
      ["~0.5 MB", "RAM at idle"],
      ["15–20 MB", "RAM in use"],
    ]);
  });

  it("keeps Free and Pro feature access aligned with the supplied plan split", () => {
    const freeFeatureIds = [
      "low-ram-launcher",
      "modrinth-curseforge-browser",
      "multi-instance-version-management",
      "standard-dark-themes",
      "manual-memory-settings",
      "standard-discord-rich-presence",
    ];
    const proFeatureIds = [
      "interactive-3d-villages",
      "rgb-and-pro-themes",
      "totem-crystal-huds-lc1-codes",
      "server-quick-launch",
      "hardware-auto-tune-pro-kits",
      "custom-discord-spotify-horizon",
    ];

    expect(FREE_PLAN_FEATURES.map(({ id }) => id)).toEqual(freeFeatureIds);
    expect(PRO_PLAN_FEATURES.map(({ id }) => id)).toEqual(proFeatureIds);
    expect(PLAN_COMPARISON.filter(({ free }) => free).map(({ id }) => id)).toEqual(freeFeatureIds);
    expect(
      PLAN_COMPARISON.filter(({ pro, free }) => pro && !free).map(({ id }) => id),
    ).toEqual(proFeatureIds);
  });

  it("uses the supplied Patreon link for Pro purchases", () => {
    expect(PRO_PURCHASE_URL).toBe(
      "https://www.patreon.com/LowCoreLauncher/posts/support-my-work-174078024?utm_medium=clipboard_copy&utm_source=copyLink&utm_campaign=postshare_creator&utm_content=join_link",
    );
  });
});