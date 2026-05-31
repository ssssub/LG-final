# Click Tracker

A small Windows-focused desktop click tracker for A/B testing.

## Setup

```powershell
pip install -r requirements.txt
```

## Run

```powershell
python main.py
```

## Basic Flow

1. Enter a session name and A/B variant.
2. Register click regions by entering an element name and capturing top-left / bottom-right coordinates.
3. Mark a region as `Back button region` if clicks inside it should count as back clicks.
4. Click `Start`.
5. Click `Finish & Save` to write the session to `click_tracking_results.xlsx`.

Each session is saved to an individual Excel worksheet. Clicks outside registered regions are recorded as `unmapped`.

## Back Count For LG Refrigerator Tests

The desktop tracker counts LG refrigerator back navigation by watching the active Chrome window title while tracking is running.

Back count increases when the active window title changes:

```text
any title other than "냉장고 | LG전자 | 공식몰 LGE.COM - Chrome"
→ "냉장고 | LG전자 | 공식몰 LGE.COM - Chrome"
```

In Excel, `Back Clicks` uses this window-title transition count. Hardware back button clicks or manually registered back regions are still exported separately as `Explicit Back Button/Region Clicks`.

## LG Refrigerator Site Analysis

For `https://www.lge.co.kr/category/refrigerators`, use `lge_site_tracker.js` in the browser to collect DOM-level behavior that a desktop coordinate tracker cannot see reliably.

Recommended browser setup:

1. Install it as a userscript in a userscript manager such as Tampermonkey.
2. Open the LG refrigerator category page.
3. Enter required product conditions in the floating panel, separated by commas.
4. Browse products normally.
5. On the final product page, set confidence and click `최종 선택`.
6. Click `JSON 저장`.
7. In this desktop app, click `Import LG JSON & Save Excel`.

Quick one-page test setup:

1. Open browser DevTools Console on the LG refrigerator category page.
2. Paste the contents of `lge_site_tracker.js` and press Enter.
3. Use the floating panel. For multi-page tracking, the userscript setup is more reliable.

The LG analysis sheet includes:

- time to final product selection
- total click count
- unique detail page visits
- back navigation count
- condition edit count
- final product name and URL
- selection confidence
- condition fulfillment rate
