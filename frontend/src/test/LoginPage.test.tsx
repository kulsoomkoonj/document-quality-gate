import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../auth";
import { LoginPage } from "../pages/LoginPage";

describe("LoginPage", () => {
  it("shows local demo credential hints", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 401,
        json: async () => ({ detail: "Not authenticated" }),
      }),
    );
    render(
      <MemoryRouter>
        <AuthProvider>
          <LoginPage />
        </AuthProvider>
      </MemoryRouter>,
    );
    expect(await screen.findByText("Local demo accounts")).toBeInTheDocument();
    expect(screen.getByText("AdminDemo!2026")).toBeInTheDocument();
    expect(screen.getByText("ReviewerDemo!2026")).toBeInTheDocument();
    expect(screen.getByText("OperatorDemo!2026")).toBeInTheDocument();
  });
});
