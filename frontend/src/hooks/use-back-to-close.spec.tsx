import { useState } from "react";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation, useNavigate } from "react-router-dom";
import { describe, expect, it } from "vitest";

import { useBackToClose } from "@/hooks/use-back-to-close";

const Page = () => {
  const [open, setOpen] = useState(false);
  const navigate = useNavigate();
  const { pathname, search } = useLocation();
  useBackToClose(open, () => setOpen(false));
  return (
    <>
      <output>{pathname}{search} {open ? "отворена" : "затворена"}</output>
      <button onClick={() => setOpen(true)}>Отворете</button>
      <button onClick={() => setOpen(false)}>Затворете</button>
      <button onClick={() => void navigate(-1)}>Назад</button>
    </>
  );
};

const show = () => render(<MemoryRouter initialEntries={["/news", "/post/1?x=1"]} initialIndex={1}><Page /></MemoryRouter>);
const press = (name: string) => userEvent.click(screen.getByRole("button", { name }));

describe("„Назад“ over a page", () => {
  it("closes what is open, and only the next one leaves the page", async () => {
    show();
    await press("Отворете");
    expect(screen.getByRole("status")).toHaveTextContent("/post/1?x=1 отворена");
    await press("Назад");
    expect(screen.getByRole("status")).toHaveTextContent("/post/1?x=1 затворена");
    await press("Назад");
    expect(screen.getByRole("status")).toHaveTextContent("/news затворена");
  });

  it("leaves nothing in the history when it is closed with its own button", async () => {
    show();
    for (let time = 0; time < 2; time += 1) {
      await press("Отворете");
      await press("Затворете");
      expect(screen.getByRole("status")).toHaveTextContent("/post/1?x=1 затворена");
    }
    await press("Назад");
    expect(screen.getByRole("status")).toHaveTextContent("/news");
  });
});
