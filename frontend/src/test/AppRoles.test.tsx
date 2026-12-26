import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { AuthProvider } from "../auth";
import type { User } from "../types";

function mockUser(user: User) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo) => {
      const url = String(input);
      if (url.endsWith("/api/auth/me")) {
        return { ok: true, status: 200, json: async () => user };
      }
      if (url.endsWith("/api/batches")) {
        return { ok: true, status: 200, json: async () => [] };
      }
      if (url.endsWith("/api/threshold-profiles")) {
        return { ok: true, status: 200, json: async () => [] };
      }
      return { ok: true, status: 200, json: async () => [] };
    }),
  );
}

describe("role-based controls", () => {
  it("hides admin and review navigation for operators", async () => {
    mockUser({ id: "u1", username: "operator", role: "operator", is_active: true });
    render(
      <MemoryRouter>
        <AuthProvider>
          <App />
        </AuthProvider>
      </MemoryRouter>,
    );
    expect(await screen.findByRole("heading", { name: "Batch upload" })).toBeInTheDocument();
    expect(screen.queryByText("Thresholds")).not.toBeInTheDocument();
    expect(screen.queryByText("Review queue")).not.toBeInTheDocument();
    expect(screen.queryByText("Audit log")).not.toBeInTheDocument();
  });

  it("shows threshold editor navigation for admins", async () => {
    mockUser({ id: "u3", username: "admin", role: "admin", is_active: true });
    render(
      <MemoryRouter>
        <AuthProvider>
          <App />
        </AuthProvider>
      </MemoryRouter>,
    );
    expect(await screen.findByText("Thresholds")).toBeInTheDocument();
    expect(screen.getByText("Review queue")).toBeInTheDocument();
    expect(screen.getByText("Audit log")).toBeInTheDocument();
  });
});
