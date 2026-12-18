ADVISOR KPI PERFORMANCE DASHBOARD  (web version of ADVISOR_PERFORMANCE_Dashboard.pbix)

DEPLOY ON NETLIFY (30 seconds)
  1. Go to https://app.netlify.com/drop
  2. Drag the ZIP (or the unzipped folder) onto the page.
  3. Done - Netlify gives you a live URL. Rename it under Site settings > Change site name.

WHAT'S INSIDE
  index.html          page shell (3 report pages: Executive, Advisor & Team Lead, Intern Breakdown)
  assets/data.js      your data (snapshot of the model tables; emails and empty note columns left out). Intern, advisor and team lead names are MASKED (replaced with made-up Indian names); all IDs and numbers are unchanged
  assets/engine.js    all KPI / DAX measures re-implemented 1:1 (no data is modified, only calculated)
  assets/app.js       interface, slicers, charts, tooltips
  assets/vendor/      Chart.js (bundled, no CDN needed)
  netlify.toml        security headers, no build step

NOTES
  * Names are masked. The data still contains scores per (masked) person, so keep the URL private or use Netlify "Password protection".
  * Period presets (Last 7 Days, This Month ...) are relative to today's date, like TODAY() in Power BI.
  * To refresh the data: replace assets/data.js with a newly exported one and re-deploy.
