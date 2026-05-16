# Railway Setup

## Required Railway variables

Set these in Railway → your service → Variables:

```txt
PLAYER_IDS=123456789 Messi
987654321 Blaza
CHECK_INTERVAL_MINUTES=15
HEADLESS=true
```

Optional manual code mode:

```txt
GIFT_CODE=YOUR_CODE_HERE
```

If `GIFT_CODE` is empty, the app fetches codes from `https://kingshot.net/api/gift-codes`.

## Recommended volume

Attach a Railway volume mounted at `/data` so `seen_codes.json`, logs, and screenshots persist after redeploys.

## Run mode

Default mode is always-on worker.

For Railway Cron, set:

```txt
RUN_ONCE=true
```

Then set the Railway Cron Schedule to something like:

```txt
*/15 * * * *
```

Cron schedules use UTC.

## Force retry a code

Delete or edit `seen_codes.json` in the volume, or change `GIFT_CODE` to a new value.
