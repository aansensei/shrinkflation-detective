export type PackageShape = "pouch" | "carton" | "tissue" | "bottle" | "box" | "tub" | "jar" | "tray";

// Names select a schematic silhouette, never a measured package dimension.
export function packageShape(name: string): PackageShape {
  const label = name.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  if (/paprika|gherkin|pickle|jam\b|marmel|sauce|salsa|honey/.test(label)) return "jar";
  if (/bessen|blueberr|strawberr|raspberr(?!y taste)|grape|cherr|tomato/.test(label)) return "tray";
  if (/twaroz|yog[hu]|yaourt|quark|skyr|cream cheese/.test(label)) return "tub";
  if (/tissue|toilet|paper towel/.test(label)) return "tissue";
  if (/drink|water|cola|juice|protein.*taste|mullermilch/.test(label)) return "bottle";
  if (/milk|milch|lait|oat beverage/.test(label)) return "carton";
  if (/toothpaste|cereal|biscuit|tea\b/.test(label)) return "box";
  return "pouch";
}
