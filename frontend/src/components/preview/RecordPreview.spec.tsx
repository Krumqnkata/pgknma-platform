import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { renderWithProviders } from "@/test/render";
import type { PreviewRecord } from "@/lib/preview-frame";
import RecordPreview from "./RecordPreview";

// What static/admin/js/record_preview.js sends for each form of the admin.
const RECORDS: [PreviewRecord, string[]][] = [
  [{ type: "event", record: { id: 0, title: "Турнир по шах", start_datetime: "2026-12-28T15:00:00", end_datetime: null, location: "Каб. 12", attendees_text: "Всички", category: "Sports", description: "Носете дъска." } }, ["Турнир по шах", "Каб. 12"]],
  [{ type: "poll", record: { id: 0, title: "Кой е създал Python?", subtitle: "", task_description: "", image_url: null, options: [{ id: 1, key: "a", text: "Гуидо ван Росум", image_url: null }, { id: 2, key: "b", text: "Линус Торвалдс", image_url: null }] } }, ["Кой е създал Python?", "Гуидо ван Росум"]],
  [{ type: "badge", record: { slug: "x", title: "Помощник", description: "Помага на другите", icon: "heart", rarity: "rare", points_reward: 10, rewards: [], condition: "Дава се от екипа", ends_at: null } }, ["Помощник", "Помага на другите"]],
];

describe("the preview next to the forms of the admin", () => {
  it.each(RECORDS)("draws $type as on the site", (shown, words) => {
    renderWithProviders(<RecordPreview {...shown} />);
    words.forEach((word) => expect(screen.getAllByText(word).length).toBeGreaterThan(0));
  });
});
