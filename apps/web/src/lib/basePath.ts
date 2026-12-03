const RAW_BASE_PATH = process.env.NEXT_PUBLIC_BASE_PATH || "";

export const BASE_PATH = RAW_BASE_PATH === "/" ? "" : RAW_BASE_PATH.replace(/\/$/, "");

/**
 * Prefixes root-relative static asset and fetch URLs with the configured basePath.
 * Next.js Link and router.push prepend basePath automatically, so pass raw routes to them.
 */
export function withBasePath(path: string): string {
  if (!path) return BASE_PATH || "/";
  if (
    path.startsWith("http://") ||
    path.startsWith("https://") ||
    path.startsWith("mailto:") ||
    path.startsWith("#") ||
    path.startsWith("data:")
  ) {
    return path;
  }
  const normalized = path.startsWith("/") ? path : `/${path}`;
  if (!BASE_PATH) return normalized;
  if (normalized === BASE_PATH || normalized.startsWith(`${BASE_PATH}/`)) {
    return normalized;
  }
  return `${BASE_PATH}${normalized}`;
}
