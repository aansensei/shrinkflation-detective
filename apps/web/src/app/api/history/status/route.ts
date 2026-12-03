import { NextResponse } from "next/server";

// Static export (output: "export") requires force-static on App Route Handlers.
// Client code calls the FastAPI /api/v1/history/status endpoint directly when configured.
export const dynamic = "force-static";

export async function GET() {
  return NextResponse.json({
    status: "not_configured",
    message:
      "Configure NEXT_PUBLIC_API_BASE_URL or NEXT_PUBLIC_API_URL to query live price history directly.",
  });
}
