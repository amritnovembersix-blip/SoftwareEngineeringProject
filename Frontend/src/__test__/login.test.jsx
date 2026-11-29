import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { api, getUser } from "../api.js";
import { AuthProvider } from "../context/AuthContext.jsx";
import LoginPage from "../pages/LoginPage.jsx";

vi.mock("../api.js", async (importOriginal) => {
  const real = await importOriginal();
  return { ...real, api: { login: vi.fn(), me: vi.fn() } };
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  sessionStorage.clear();
  localStorage.clear();
});

function renderLogin() {
  return render(
    <MemoryRouter>
      <AuthProvider>
        <LoginPage />
      </AuthProvider>
    </MemoryRouter>
  );
}

describe("LoginPage", () => {
  it("has no role picker", () => {
    renderLogin();
    expect(screen.queryByLabelText("Choose your role")).toBeNull();
    expect(screen.queryByRole("button", { name: /admin/i })).toBeNull();
  });

  it("logs in an admin (principal) account with just email and password", async () => {
    api.login.mockResolvedValue({ token: "t", id: 1, email: "admin@sass.test", name: "Dr. Lee", role: "admin", teacher_id: null });
    renderLogin();
    await userEvent.type(screen.getByLabelText(/email/i), "admin@sass.test");
    await userEvent.type(screen.getByLabelText(/^password$/i), "pw");
    await userEvent.click(screen.getByRole("button", { name: /sign in/i }));
    expect(api.login).toHaveBeenCalledWith("admin@sass.test", "pw");
    expect(screen.queryByRole("alert")).toBeNull();
    expect(getUser().role).toBe("admin");
  });
});
