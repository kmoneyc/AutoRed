# GitHub Actions setup

This project includes a scheduled GitHub Actions workflow at:

```txt
.github/workflows/redeem.yml
```

It runs the bot every 30 minutes and also lets you run it manually from the GitHub Actions tab.

## 1. Push this folder to GitHub

Create a GitHub repo, then upload/push the project files.

Make sure this file exists in the repo:

```txt
.github/workflows/redeem.yml
```

## 2. Add your GitHub Actions secrets

Go to:

```txt
Repo → Settings → Secrets and variables → Actions → New repository secret
```

Add this required secret:

```txt
PLAYER_IDS
```

Example value using one player per line:

```txt
123456789 Messi
987654321 Blaza
555666777 PlayerThree
```

You can also use semicolons:

```txt
123456789 Messi;987654321 Blaza;555666777 PlayerThree
```

Optional secret for one manual code:

```txt
GIFT_CODE
```

If `GIFT_CODE` is empty or missing, the script uses the API URL in `main.py`.

## 3. Optional repo variable

Go to:

```txt
Repo → Settings → Secrets and variables → Actions → Variables → New repository variable
```

Optional:

```txt
API_URL=https://kingshot.net/api/gift-codes
```

## 4. Run it manually

Go to:

```txt
Repo → Actions → Run Gift Code Redeemer → Run workflow
```

Open the latest run and check logs.

## 5. Check output

After every run, GitHub uploads an artifact called:

```txt
giftcode-run-output
```

It can include:

```txt
logs/
screenshots/
seen_codes.json
```

## Notes

- The workflow uses Docker so Chrome/Selenium dependencies are installed inside the container.
- The workflow caches `.gha-data`, which stores `seen_codes.json`, so API mode should not keep trying the same old codes every scheduled run.
- If you want a different schedule, edit this line in `.github/workflows/redeem.yml`:

```yaml
- cron: "*/30 * * * *"
```

Examples:

```yaml
- cron: "*/15 * * * *" # every 15 minutes
- cron: "0 * * * *"     # every hour
```
