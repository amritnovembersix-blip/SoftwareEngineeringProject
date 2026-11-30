import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { api, saveSession } from "../api.js";
import Layout from "../components/Layout.jsx";
import { AuthProvider } from "../context/AuthContext.jsx";

vi.mock("../api.js", async (importOriginal) => {
  const real = await importOriginal();
  return { ...real, api: { me: vi.fn(), classrooms: vi.fn(), notifications: vi.fn() } };
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  sessionStorage.clear();
});

function renderAs(role, classes = [], path = "/") {
  saveSession({ token: "t", id: 1, email: "x@sass.test", name: "Dr. Lee", role, teacher_id: null });
  api.me.mockRejectedValue(new Error("offline"));
  api.classrooms.mockResolvedValue(classes);
  api.notifications.mockResolvedValue([]);
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <Layout>
          <p>page</p>
        </Layout>
      </AuthProvider>
    </MemoryRouter>
  );
}

describe("Layout", () => {
  it("labels an admin account Principal", () => {
    renderAs("admin");
    expect(screen.getByText("Principal")).toBeTruthy();
    expect(screen.queryByText("Admin")).toBeNull();
  });

  it("labels a teacher account Teacher", () => {
    renderAs("teacher");
    expect(screen.getByText("Teacher")).toBeTruthy();
  });
});

const cls = (id, name, grade_level) => ({ id, name, grade_level, subject: "ela" });
const MANY = [
  cls("e9a", "English 9, Period 1", 9), cls("e9b", "English 9, Period 2", 9),
  cls("e10a", "English 10, Period 3", 10), cls("e10b", "English 10, Period 4", 10),
  cls("e12a", "English 12, Period 5", 12), cls("e12b", "English 12, Period 6", 12),
  cls("e12c", "English 12, Period 7", 12), cls("e11a", "English 11, Period 8", 11),
  cls("e11b", "English 11, Period 9", 11),
];
const nav = () => screen.getByRole("navigation");

describe("sidebar for a teacher", () => {
  it("opens only the course of the class being viewed; the others expand on click", async () => {
    renderAs("teacher", MANY, "/classrooms/e10b");
    expect(await within(nav()).findByRole("link", { name: "English 10, Period 4" })).toBeTruthy();
    expect(within(nav()).queryByRole("link", { name: "English 9, Period 1" })).toBeNull();
    const english9 = within(nav()).getByRole("button", { name: /English 9/ });
    expect(english9.getAttribute("aria-expanded")).toBe("false");
    expect(english9.textContent).toMatch(/2/); // how many sections
    await userEvent.click(english9);
    expect(within(nav()).getByRole("link", { name: "English 9, Period 1" })).toBeTruthy();
  });

  it("opens a teacher's only course", async () => {
    renderAs("teacher", MANY.slice(0, 2));
    expect(await within(nav()).findByRole("link", { name: "English 9, Period 2" })).toBeTruthy();
  });

  it("has a class filter when there are many classes", async () => {
    renderAs("teacher", MANY);
    const box = await within(nav()).findByRole("searchbox", { name: "Find a class" });
    await userEvent.type(box, "period 7");
    expect(within(nav()).getByRole("link", { name: "English 12, Period 7" })).toBeTruthy();
    expect(within(nav()).queryByRole("link", { name: "English 12, Period 5" })).toBeNull();
    expect(within(nav()).queryByRole("button", { name: /English 9/ })).toBeNull();
  });
});

describe("sidebar for the principal", () => {
  it("lists grade levels, not every class", async () => {
    renderAs("admin", MANY);
    const grade12 = await within(nav()).findByRole("link", { name: /Grade 12/ });
    expect(grade12.getAttribute("href")).toBe("/grades/12");
    expect(grade12.textContent).toMatch(/3 classes/);
    expect(within(nav()).queryByRole("link", { name: "English 12, Period 5" })).toBeNull();
    expect(within(nav()).queryByText(/comparison/)).toBeNull();
  });

  it("shows the class being viewed under its grade", async () => {
    renderAs("admin", MANY, "/classrooms/e9b/students");
    expect(await within(nav()).findByRole("link", { name: "English 9, Period 2" })).toBeTruthy();
    expect(within(nav()).queryByRole("link", { name: "English 9, Period 1" })).toBeNull();
  });
});
