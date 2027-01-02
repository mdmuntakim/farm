# Publisher-reported ad metrics (provider-neutral)

This package reports **real publisher-exported metrics only**. It does not generate traffic, ad clicks, impressions, or revenue. It does not use browser `onclick` events to infer CPM.

## Import a report

1. Sign in to the ad provider that actually serves ads on your site.
2. Export the provider's statistics as CSV for the desired date range. Include date, impressions, and publisher revenue. Site/zone columns are optional.
3. Run:

   ```bash
   python ad_reporting/import_report.py /path/to/provider-export.csv --output ad_reporting/report.json --currency USD
   ```

4. If your provider uses different CSV headers, map them explicitly:

   ```bash
   python ad_reporting/import_report.py report.csv \
     --date-col Day --impressions-col Impressions \
     --revenue-col Profit --site-col Site --zone-col Zone \
     --output report.json --currency USD
   ```

5. Open `ad_reporting/dashboard.html` in a browser and select the generated `report.json` file. The dashboard is local-only; no earnings are sent to a server.

The importer validates rows, aggregates daily records, and calculates blended CPM as total reported revenue / total reported impressions × 1,000. Zero impressions yields CPM `N/A`, never a fabricated value.

## Provider notes

The public `auto-rate-hub` repository currently has an `ads_config.js` that declares Monetag enabled and selects `provider: "monetag"`, and its homepage source includes a Monetag script tag. This indicates the public source is configured for Monetag, but it does **not** prove publisher account approval, that ads are being served, or that revenue has accrued. Verify the site and zone status in the publisher dashboard. If you truly want a different provider, change the website's own ad configuration only after that provider approves the site and supplies its official tags.

For Monetag, export statistics from its publisher dashboard. Monetag documents that its stats are based on ad impressions (not page views) and may update hourly / be revised during the day. The CSV importer intentionally uses the provider export rather than guessing undocumented API endpoints.

## Keep the report private

`report.json` contains revenue data. Do not commit it to a public GitHub Pages repository unless you deliberately want those figures public. The dashboard can be opened locally and reads the file selected by the user.

## Scope and deployment

The uploaded ZIP is the browser-QA automation project, not the `auto-rate-hub` website source. This folder is an optional local reporting utility; it does not modify the live website or change its ad-serving tags. The QA workflow remains separate and must never click ad units or multiply traffic/impressions.
