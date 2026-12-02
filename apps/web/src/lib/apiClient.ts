import type {
  MacroHealthResponse,
  ProductInspectorResponse,
  WallOfShameResponse,
} from "@/lib/types";
import {
  buildMockInspector,
  buildMockMacroHealth,
  buildMockWallOfShame,
} from "@/mocks/sampleData";

const USE_MOCK = process.env.NEXT_PUBLIC_USE_MOCK_DATA !== "false";
const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");

export function isSampleMode(): boolean {
  return USE_MOCK;
}

async function fetchJson<T>(path: string): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(`API request failed (${res.status}) for ${path}`);
  }
  return (await res.json()) as T;
}

export async function getWallOfShame(): Promise<WallOfShameResponse> {
  if (USE_MOCK) {
    return buildMockWallOfShame();
  }
  return fetchJson<WallOfShameResponse>("/api/v1/products/wall-of-shame");
}

export async function getProductInspector(
  productId: string,
): Promise<ProductInspectorResponse | null> {
  if (USE_MOCK) {
    return buildMockInspector(productId);
  }
  try {
    return await fetchJson<ProductInspectorResponse>(
      `/api/v1/products/${encodeURIComponent(productId)}/inspector`,
    );
  } catch {
    return null;
  }
}

export async function getMacroHealth(): Promise<MacroHealthResponse> {
  if (USE_MOCK) {
    return buildMockMacroHealth();
  }
  return fetchJson<MacroHealthResponse>("/api/v1/macro-health");
}
