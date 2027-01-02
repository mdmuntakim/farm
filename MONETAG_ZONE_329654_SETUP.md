# Monetag integration details

Configured publisher ad zones:
- `329654`
- `329653`

## Both tags

Add both exact tags near the top of the `<head>` section of your actual website HTML (for example, `index.html`):

```html
<script src="https://quge5.com/88/tag.min.js" data-zone="329654" async data-cfasync="false"></script>
<script src="https://quge5.com/88/tag.min.js" data-zone="329653" async data-cfasync="false"></script>
```

The tags are listed separately so each zone can load independently. Confirm both zones are approved and active in your Monetag publisher dashboard.

## Important project boundary

This ZIP is the browser QA runner and publisher-reporting utility. It does not contain the `auto-rate-hub` website source HTML, so these tags cannot be inserted into the live website by this package. Do not put the tags in `bot.py`, the QA runner, or the reporting dashboard: they belong in the website page's `<head>`.

A ready-to-copy snippet is also provided in `MONETAG_BOTH_ZONES.html`.

## Verify installation

1. Add both tags to the deployed website HTML `<head>`.
2. Open the deployed page source and search for `329654` and `329653`.
3. In Monetag, use **Installation Check** for each zone.
4. Test with ad blockers disabled. Do not repeatedly click ads or automate ad views.
5. Check Monetag's publisher statistics for actual impressions and revenue.

A page visit or QA check is not an ad impression. CPM in the included reporting utility is calculated only from real publisher-exported impressions and revenue.
