import { useContext, useEffect } from "react";
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { PencilProvider } from "@/components/pencil/PencilProvider";
import { SiteText } from "@/components/pencil/SiteText";
import { PencilContext, type PencilRights } from "@/contexts/pencil-context";
import { changeWithPencil, PencilConflict } from "@/lib/api";
import { renderWithProviders } from "@/test/render";

vi.mock("@/lib/api", async (importOriginal) => ({ ...await importOriginal<typeof import("@/lib/api")>(), changeWithPencil: vi.fn() }));

const Staff = ({ rights }: { rights: PencilRights }) => {
  const { setOn, setRights } = useContext(PencilContext);
  useEffect(() => { setOn(true); setRights(rights); }, [rights, setOn, setRights]);
  return null;
};
const all: PencilRights = { content: true, page: false, post: false };
const page = (rights?: PencilRights) => renderWithProviders(
  <PencilProvider>
    {rights && <Staff rights={rights} />}
    <a href="/events"><SiteText doc="contact" at="address" /></a>
  </PencilProvider>,
);

describe("the pencil", () => {
  afterEach(() => vi.mocked(changeWithPencil).mockReset());

  it("is not there for visitors and for those without the right", () => {
    page();
    expect(screen.queryByTitle("Промени този текст")).toBeNull();
    page({ ...all, content: false, post: true });
    expect(screen.queryByTitle("Промени този текст")).toBeNull();
  });

  it("opens the text instead of the link around it and sends what was there before", async () => {
    vi.mocked(changeWithPencil).mockResolvedValue();
    page(all);
    const text = screen.getByTitle("Промени този текст");
    expect(fireEvent.click(text)).toBe(false); // the link does not lead away
    const field = await screen.findByRole("textbox", {}, { timeout: 5000 });
    const before = (field as HTMLTextAreaElement).value;
    fireEvent.change(field, { target: { value: "Нов адрес" } });
    fireEvent.click(screen.getByRole("button", { name: "Запази" }));
    await waitFor(() => expect(changeWithPencil).toHaveBeenCalledWith({ target: "content:contact", path: ["address"], before, value: "Нов адрес" }));
    await waitFor(() => expect(screen.queryByRole("textbox")).toBeNull());
  });

  it("asks once more when somebody else has changed the same text", async () => {
    vi.mocked(changeWithPencil).mockRejectedValueOnce(new PencilConflict("Някой промени този текст междувременно.", "Чужд адрес")).mockResolvedValueOnce();
    page(all);
    fireEvent.click(screen.getByTitle("Промени този текст"));
    fireEvent.change(await screen.findByRole("textbox", {}, { timeout: 5000 }), { target: { value: "Моят адрес" } });
    fireEvent.click(screen.getByRole("button", { name: "Запази" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("междувременно");
    fireEvent.click(screen.getByRole("button", { name: "Запази моя текст" }));
    await waitFor(() => expect(changeWithPencil).toHaveBeenLastCalledWith(expect.objectContaining({ before: "Чужд адрес", value: "Моят адрес" })));
  });
});
