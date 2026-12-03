# Sleuth Cap

Sleuth Cap is a capital A with a tilted hat and an eye looking to the right. Use the separate 16 px and 32 px drawings at their native sizes. Their hat and eye are enlarged, and the coral stripe is absent. Use the full drawing at larger sizes. The horizontal lockup includes the full site name at phone widths.

The wordmark uses Fredoka at weight 650 and width 100. The approved outlines and optical drawings are in `sleuth-cap.json`. The outline source is Fredoka from the Google Fonts repository, Git blob `349b6ecef8a358ede29b7bf74a08196be5d71b25`, under the SIL Open Font License 1.1. The application serves vector outlines without shipping the font itself.

[Font license](https://github.com/google/fonts/blob/main/ofl/fredoka/OFL.txt)

## Generate and inspect

From the repository root, run `python brand/build_icons.py` after installing the web app's declared dependencies. The generator uses Pillow and the Sharp renderer available in the installed Next.js dependency tree. It writes SVG symbols, lockups and pinned tab, PNG and ICO favicons, Apple and Android icons, manifests, Windows tiles and two 1200 by 630 share images.

Open `brand/preview.html` to inspect the transparent light and dark lockups, larger icons and raster favicons at native and enlarged sizes. The 512 px maskable art stays within the Android safe circle.
