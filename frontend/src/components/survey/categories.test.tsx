import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";
import { afterEach, expect, test, vi } from "vitest";
import ru from "../../../messages/ru.json";
import { NEW_TEMPLATE, pointsLine, resizePoints, type CategoryItem } from "@/lib/categories";
import { CategoryDialog } from "./category-dialog";
import { CategorySelect } from "./category-select";

const T = ru.Categories;
const category = (name: string, change: Partial<CategoryItem> = {}): CategoryItem => ({
  id: name,
  name_ru: name,
  name_ky: name,
  description_ru: `Описание: ${name}`,
  description_ky: "",
  template: NEW_TEMPLATE,
  is_active: true,
  survey_count: 0,
  ...change,
});

HTMLDialogElement.prototype.showModal = function () {
  this.open = true;
};
HTMLDialogElement.prototype.close = function () {
  this.open = false;
};

const show = (children: ReactNode) =>
  render(
    <NextIntlClientProvider locale="ru" messages={ru}>
      {children}
    </NextIntlClientProvider>,
  );

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("points follow the number of options", () => {
  expect(resizePoints([], 4)).toEqual([0, 1, 2, 3]);
  expect(resizePoints([10, 5, 0], 2)).toEqual([10, 5]);
  expect(resizePoints([10, 20], 3)).toEqual([10, 20, 21]);
  expect(pointsLine([0, 2])).toBe("A\u00a0—\u00a00, B\u00a0—\u00a02");
});

test("a new category sends the rules of its table", async () => {
  const fetched = vi.fn<(url: string, init: { body: string }) => Promise<Response>>(async () =>
    Response.json(category("Кружки")),
  );
  vi.stubGlobal("fetch", fetched);
  const saved = vi.fn();
  show(<CategoryDialog category={null} onClose={() => {}} onSaved={saved} />);
  const write = (label: string, value: string) =>
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
  write(ru.Schools.nameRu, "Кружки");
  write(ru.Schools.nameKy, "Ийримдер");
  write(T.options, "3");
  fireEvent.click(screen.getByLabelText(new RegExp(`^${T.points}`)));
  write("Вариант C", "5");
  fireEvent.click(screen.getByLabelText(new RegExp(`^${T.section}`)));
  expect(screen.queryByLabelText(new RegExp(T.active))).toBeNull();
  fireEvent.click(screen.getByText(ru.Common.save));
  await vi.waitFor(() => expect(saved).toHaveBeenCalled());
  expect(JSON.parse(fetched.mock.calls[0]![1].body)).toEqual({
    name_ru: "Кружки",
    name_ky: "Ийримдер",
    description_ru: "",
    description_ky: "",
    template: { ...NEW_TEMPLATE, options: 3, points: [0, 1, 5], section: true },
    is_active: true,
  });
});

test("a category that is switched off is offered only to a survey that has it", async () => {
  const list = [category("Общий"), category("Старая", { is_active: false })];
  vi.stubGlobal("fetch", async () => Response.json(list));
  const names = () => screen.getAllByRole("option").map((option) => option.textContent);
  const chosen = vi.fn();
  show(<CategorySelect value={null} onChange={chosen} />);
  await screen.findByText("Общий");
  expect(names()).toEqual([T.none, "Общий"]);
  fireEvent.change(screen.getByLabelText(T.label), { target: { value: "Общий" } });
  expect(chosen).toHaveBeenCalledWith("Общий");
  cleanup();
  show(<CategorySelect value="Старая" onChange={chosen} />);
  await screen.findByText("Описание: Старая");
  expect(names()).toEqual([T.none, "Общий", "Старая"]);
});
