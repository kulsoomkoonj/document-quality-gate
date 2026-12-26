import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../auth";
import { PageReviewPage } from "../pages/PageReviewPage";
import type { PageDetail, User } from "../types";

const page: PageDetail = {
  id: "page-1",
  document_id: "doc-1",
  batch_id: "batch-1",
  page_number: 1,
  width: 1240,
  height: 1754,
  machine_decision: "reject",
  final_decision: "reject",
  status: "analyzed",
  original_filename: "blurred.png",
  dhash: "abcd",
  ahash: "ef01",
  quality_results: [
    {
      metric: "blur",
      score: 1.1,
      threshold: { pass_min: 90, review_min: 40 },
      outcome: "reject",
      reason: "Laplacian variance 1.1 is below the reject floor 40.0; the page looks blurred.",
      details: {},
    },
  ],
  reviews: [],
};

function mockSession(user: User) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo) => {
      const url = String(input);
      if (url.endsWith("/api/auth/me")) {
        return { ok: true, status: 200, json: async () => user };
      }
      if (url.endsWith("/api/pages/page-1")) {
        return { ok: true, status: 200, json: async () => page };
      }
      return { ok: false, status: 404, json: async () => ({ detail: "missing" }) };
    }),
  );
}

function renderReview() {
  return render(
    <MemoryRouter initialEntries={["/pages/page-1"]}>
      <AuthProvider>
        <Routes>
          <Route path="/pages/:pageId" element={<PageReviewPage />} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe("PageReviewPage", () => {
  it("shows metric scores and hides override controls for operators", async () => {
    mockSession({ id: "u1", username: "operator", role: "operator", is_active: true });
    renderReview();
    expect(await screen.findByText("Metric scores")).toBeInTheDocument();
    expect(screen.getByText(/Laplacian variance/)).toBeInTheDocument();
    expect(screen.getByText(/pass_min=90/)).toBeInTheDocument();
    expect(screen.getByText(/Operators can inspect scores/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save override" })).not.toBeInTheDocument();
  });

  it("shows the reviewer override form for reviewers", async () => {
    mockSession({ id: "u2", username: "reviewer", role: "reviewer", is_active: true });
    renderReview();
    expect(await screen.findByRole("button", { name: "Save override" })).toBeInTheDocument();
    expect(screen.getByLabelText("Comment")).toBeInTheDocument();
  });
});
