import { expect, test } from "@playwright/test";

const page = (path: string) => ({
  id: 9, path, title: "Новини", label: "", text: "", art: "document", picture: "",
  blocks: [{ type: "text", text: "Имате новина от училище?" }, { type: "itself" }, { type: "button", label: "Пратете ни я", link: "/contact" }],
});

test("blocks from the team stand above and below a page of the site, and only there", async ({ page: tab }) => {
  await tab.route("**/api/**", (route) => {
    const { pathname } = new URL(route.request().url());
    if (pathname.endsWith("/api/site-status/")) return route.fulfill({ json: { maintenance_mode: false, content_version: "2.000" } });
    if (pathname.endsWith("/api/site-content/")) return route.fulfill({ json: { version: "2.000", changes: {}, around: ["/faq"] } });
    if (pathname.endsWith("/api/pages/faq/")) return route.fulfill({ json: page("/faq") });
    if (pathname.endsWith("/api/privacy-policy/")) return route.fulfill({ json: { date: "2026-09-27", content: "Политика" } });
    return route.fulfill({ json: [] });
  });
  await tab.goto("/faq");
  const above = tab.getByRole("complementary", { name: "Преди страницата" });
  const below = tab.getByRole("complementary", { name: "Още към страницата" });
  await expect(above).toContainText("Имате новина от училище?");
  await expect(below.getByRole("link", { name: "Пратете ни я" })).toHaveAttribute("href", "/contact");
  const heading = tab.getByRole("heading", { name: /Често задавани въпроси/i });
  const top = async (part: typeof above) => (await part.boundingBox())!.y;
  expect(await top(above)).toBeLessThan(await top(heading));
  expect(await top(heading)).toBeLessThan(await top(below));

  await below.getByRole("link", { name: "Пратете ни я" }).click();
  await expect(tab).toHaveURL(/\/contact$/);
  await expect(tab.getByRole("complementary", { name: "Още към страницата" })).toHaveCount(0);
});
