# Static dashboard for Cloudflare Pages or Vercel

This is a browser-side version of the Zippto dashboard. It keeps the same city, IST hour-band, week, and experiment-group filters, line charts, city comparisons, and order-detail drill-down. The page reads the compact `dashboard_data.json.gz` file and needs no running Python server, so the static hosting option does not have Render's idle spin-down.

## Cloudflare Pages

1. In Cloudflare, open **Workers & Pages → Create application → Pages → Connect to Git**.
2. Choose `Girish1901/zippto-night-owl` and the `main` branch.
3. Use no build command and set the build output directory to `cloudflare_site`.
4. Deploy. Copy the resulting `*.pages.dev` URL into the submission form and test it in a private browser window.

## Vercel

Import the same GitHub repo, set the root directory to `cloudflare_site`, choose the **Other** framework preset, and leave the build command blank. Deploy the generated public URL.

## Refresh the static data

After rebuilding the processed dashboard exports, run `python cloudflare_site/build_data.py`. It writes the compressed browser data file used by `index.html`.
