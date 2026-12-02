import { NextResponse } from "next/server";

export const dynamic = "force-dynamic";

export async function GET() {
  const base = (
    process.env.API_INTERNAL_URL ||
    process.env.NEXT_PUBLIC_API_URL ||
    "http://127.0.0.1:8000"
  ).replace(/\/$/, "");
  try {
    const response = await fetch(`${base}/api/v1/history/status`, {
      cache: "no-store",
      signal: AbortSignal.timeout(12_000),
    });
    if (!response.ok) throw new Error("History service unavailable");
    return NextResponse.json(await response.json());
  } catch {
    return NextResponse.json(
      { status: "unavailable", message: "The saved price history could not be reached." },
      { status: 503 },
    );
  }
}
