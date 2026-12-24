import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const json = (body: unknown, status: number) => new Response(JSON.stringify(body), { status });

describe("error messages", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    vi.resetModules();
    vi.stubGlobal("fetch", fetchMock);
    vi.spyOn(console, "error").mockImplementation(() => undefined);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    fetchMock.mockReset();
  });

  it("explains a lost connection instead of „Failed to fetch“", async () => {
    fetchMock.mockRejectedValue(new TypeError("Failed to fetch"));
    const { getEvents, login } = await import("@/lib/api");

    await expect(getEvents()).rejects.toThrow("Няма връзка със сайта. Проверете интернета и опитайте пак.");
    await expect(login({ username: "a", password: "b", captcha_answer: "c" })).rejects.toThrow("Няма връзка със сайта.");
  });

  it("explains a page that came instead of data", async () => {
    fetchMock.mockResolvedValue(new Response("<html></html>", { status: 200 }));
    const { getEvents } = await import("@/lib/api");

    await expect(getEvents()).rejects.toThrow("Отговорът на сайта не пристигна цял.");
  });

  it("keeps a cancelled request recognisable", async () => {
    fetchMock.mockRejectedValue(new DOMException("Aborted", "AbortError"));
    const { apiRequest } = await import("@/lib/api_auth");

    await expect(apiRequest("/api/events/")).rejects.toHaveProperty("name", "AbortError");
  });

  it("names the fields in Bulgarian and hides the technical ones", async () => {
    const { getApiErrorMessage } = await import("@/lib/api");

    expect(await getApiErrorMessage(json({ password2: ["Това поле е задължително."] }, 400), "Не успя."))
      .toBe("Повторена парола: Това поле е задължително.");
    expect(await getApiErrorMessage(json({ captcha: ["Проверката не успя."] }, 400), "Не успя."))
      .toBe("Проверката не успя.");
  });

  it("says why and what to do when the server sent no text", async () => {
    const { getApiErrorMessage } = await import("@/lib/api");
    const page = (status: number) => new Response("<html></html>", { status });

    expect(await getApiErrorMessage(page(502), "Новините не се заредиха."))
      .toBe("Новините не се заредиха. Сайтът има проблем в момента. Опитайте пак след малко.");
    expect(await getApiErrorMessage(page(413), "Мемето не беше изпратено."))
      .toBe("Мемето не беше изпратено. Файлът е твърде голям.");
  });
});
