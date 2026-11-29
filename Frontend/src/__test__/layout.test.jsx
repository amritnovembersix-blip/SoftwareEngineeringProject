import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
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

function renderAs(role, classes = []) {
  saveSession({ token: "t", id: 1, email: "x@sass.test", name: "Dr. Lee", role, teacher_id: null });
  api.me.mockRejectedValue(new Error("offline"));
  api.classrooms.mockResolvedValue(classes);
  api.notifications.mockResolvedValue([]);
  return render(
    <MemoryRouter>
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
