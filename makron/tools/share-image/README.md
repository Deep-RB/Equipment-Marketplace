# Favicon and link-preview image

The build puts these files beside `index.html`, and `build.mjs` (`headTags`) adds the tags that point to them:

| File | Used for |
|---|---|
| `web/public/og-image.jpg` (1200×630) | The picture shown when the link is shared: WhatsApp, Facebook, Messenger, LinkedIn, X, Slack. |
| `web/public/favicon-32.png` | Browser-tab icon. The single-file build inlines it, so it also works offline. |
| `web/public/favicon.ico` | Icon for browsers and crawlers that ask for `/favicon.ico`. |
| `web/public/apple-touch-icon.png` (180×180) | Icon used when the site is added to an iPhone home screen. |

Remake them after a brand change:

```
python3 tools/share-image/make-icons.py web/public web/public   # favicon.ico, favicon-32.png, apple-touch-icon.png
node tools/share-image/render.cjs                               # og-image.jpg from og-image.html
npm run build
```

The share image's absolute address comes from `SITE_URL`, which defaults to `https://machineries.rental.thingbd.com`. To build for another host, run `SITE_URL=https://example.com npm run build`. Link previews are cached by each app; after changing the image, use Facebook's Sharing Debugger ("Scrape Again") to refresh it there.
