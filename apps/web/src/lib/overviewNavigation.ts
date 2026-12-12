const STUDY_ANCHORS = new Set(["#headline-sizes", "#size-categories", "#case-browser", "#shop-cta"]);

export function legacyStudyDestination(hash: string): string | null {
  return STUDY_ANCHORS.has(hash) ? `/findings${hash}` : null;
}
