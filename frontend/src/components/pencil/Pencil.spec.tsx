import { useContext, useEffect } from "react";
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import PencilDialog from "@/components/pencil/PencilDialog";
import { PencilProvider } from "@/components/pencil/PencilProvider";
import { SiteText } from "@/components/pencil/SiteText";
import { PencilContext, type PencilRights } from "@/contexts/pencil-context";
import { Toaster } from "@/components/ui/toaster";
import { changeWithPencil, getEarlierTexts, PencilConflict } from "@/lib/api";
import { renderWithProviders } from "@/test/render";

vi.mock("@/lib/api", async (importOriginal) => ({ ...await importOriginal<typeof import("@/lib/api")>(), changeWithPencil: vi.fn(), getEarlierTexts: vi.fn() }));

// The real one needs a browser. Like it, this one reads its text only once.
vi.mock("@/components/pencil/MarkdownField", () => ({
  default: ({ value, onChange }: { value: string; onChange: (value: string) => void }) => <textarea aria-label="Текст" defaultValue={value} onChange={(event) => onChange(event.target.value)} />,
}));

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
    <Toaster />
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
    vi.mocked(changeWithPencil).mockResolvedValue({ value: "Нов адрес", waiting: false });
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

  it("brings the text back with one press after saving", async () => {
    vi.mocked(changeWithPencil).mockImplementation(async ({ value }) => ({ value: value.trim(), waiting: false }));
    page(all);
    fireEvent.click(screen.getByTitle("Промени този текст"));
    const field = await screen.findByRole("textbox", {}, { timeout: 5000 });
    const before = (field as HTMLTextAreaElement).value;
    fireEvent.change(field, { target: { value: "Нов адрес " } });
    fireEvent.click(screen.getByRole("button", { name: "Запази" }));
    await waitFor(() => expect(screen.queryByRole("textbox")).toBeNull()); // the message of this change has come
    fireEvent.click(screen.getByRole("button", { name: "Върни" }));
    await waitFor(() => expect(changeWithPencil).toHaveBeenLastCalledWith({ target: "content:contact", path: ["address"], before: "Нов адрес", value: before }));
    expect(await screen.findByText("Върнато")).toBeInTheDocument();
  });

  it("puts an earlier text in the field, and it goes on the site only with „Запази“", async () => {
    vi.mocked(getEarlierTexts).mockResolvedValue([{ when: "2026-12-26T12:20:00Z", who: "Крум", text: "Стар адрес", gone: "", came: "" }]);
    vi.mocked(changeWithPencil).mockResolvedValue({ value: "Стар адрес", waiting: false });
    page(all);
    fireEvent.click(screen.getByTitle("Промени този текст"));
    const field = await screen.findByRole("textbox", {}, { timeout: 5000 });
    expect(getEarlierTexts).not.toHaveBeenCalled();
    const list = screen.getByText("Предишни текстове").closest("details")!;
    list.open = true;
    fireEvent(list, new Event("toggle"));
    const earlier = await screen.findByRole("button", { name: /Стар адрес/ });
    expect(earlier).toHaveTextContent("после го смени Крум");
    fireEvent.click(earlier);
    expect(field).toHaveValue("Стар адрес");
    expect(changeWithPencil).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Запази" }));
    await waitFor(() => expect(changeWithPencil).toHaveBeenCalledWith(expect.objectContaining({ value: "Стар адрес" })));
  });

  it("shows an earlier text also in the big editor", async () => {
    vi.mocked(getEarlierTexts).mockResolvedValue([{ when: "2026-12-26T12:20:00Z", who: "", text: `## Старо ${"дума ".repeat(60)}`, gone: "Старо", came: "Ново" }]);
    renderWithProviders(<PencilDialog text={{ target: "post:7", path: ["content"], text: "## Ново", markdown: true }} onClose={vi.fn()} />);
    expect(await screen.findByLabelText("Текст")).toHaveValue("## Ново");
    const list = screen.getByText("Предишни текстове").closest("details")!;
    list.open = true;
    fireEvent(list, new Event("toggle"));
    const earlier = (await screen.findByText("Старо", { selector: "del" })).closest("button")!;
    expect(earlier).toHaveTextContent("Махнато: СтароДобавено: + Ново");
    expect(earlier).not.toHaveTextContent("дума"); // only what was changed in a long text
    fireEvent.click(earlier);
    expect(screen.getByLabelText<HTMLTextAreaElement>("Текст").value).toMatch(/^## Старо дума/);
    fireEvent.change(screen.getByLabelText("Текст"), { target: { value: "## Старо, но поправено" } });
    fireEvent.click(earlier);
    expect(screen.getByLabelText<HTMLTextAreaElement>("Текст").value).toMatch(/^## Старо дума/);
  });

  it("says that the change of an author waits, before and after saving", async () => {
    vi.mocked(changeWithPencil).mockResolvedValue({ value: "Старо", waiting: true });
    const { rerender } = renderWithProviders(<><PencilDialog text={{ target: "post:7", path: ["title"], text: "Старо" }} waits onClose={vi.fn()} /><Toaster /></>);
    expect(screen.getByText(/промяната първо чака редактор/)).toBeInTheDocument();
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "Ново" } });
    fireEvent.click(screen.getByRole("button", { name: "Запази" }));
    expect(await screen.findByText("Чака одобрение")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Върни" })).toBeNull();
    rerender(<PencilDialog text={{ target: "post:7", path: ["title"], text: "Старо" }} onClose={vi.fn()} />);
    expect(screen.getByText("Промяната се вижда веднага от всички.")).toBeInTheDocument();
  });

  it("asks once more when somebody else has changed the same text", async () => {
    vi.mocked(changeWithPencil).mockRejectedValueOnce(new PencilConflict("Някой промени този текст междувременно.", "Чужд адрес")).mockResolvedValueOnce({ value: "Моят адрес", waiting: false });
    page(all);
    fireEvent.click(screen.getByTitle("Промени този текст"));
    fireEvent.change(await screen.findByRole("textbox", {}, { timeout: 5000 }), { target: { value: "Моят адрес" } });
    fireEvent.click(screen.getByRole("button", { name: "Запази" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("междувременно");
    fireEvent.click(screen.getByRole("button", { name: "Запази моя текст" }));
    await waitFor(() => expect(changeWithPencil).toHaveBeenLastCalledWith(expect.objectContaining({ before: "Чужд адрес", value: "Моят адрес" })));
  });
});
