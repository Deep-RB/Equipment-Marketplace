# MAKRON — one-page app

`index.html` is the complete MAKRON frontend prototype in a single file: pages, scripts, styles, machine photos, logos, the hero video and the tab icon are all inside it. On its own it works fully.

The three small files next to it are for hosting:

- `og-image.jpg` is the picture shown when the link is shared on WhatsApp, Facebook, LinkedIn or X.
- `favicon.ico` is the icon for browsers and crawlers that request `/favicon.ico`.
- `apple-touch-icon.png` is the iPhone home-screen icon.

The page's share tags point to `https://machineries.rental.thingbd.com/og-image.jpg`. To host it elsewhere, rebuild with `SITE_URL` set (see `makron/tools/share-image/README.md`).

- **Open it:** download `index.html` and double-click it (Chrome, Edge or Firefox), or serve this folder with any static web host.
- **Sign in:** use the one-tap Provider Demo, Renter Demo or Admin Demo buttons on the login page. The role switch in the top bar changes account without losing data.
- **Data:** everything is demo data saved in your browser only. **Reset demo** in the top bar restores the starting data.

The only outside request is the optional Helvetica Now web font; without a connection the page uses Helvetica or Arial.

This file is generated. Change the source in `makron/` and run `npm run build` there; the build rewrites this file.
