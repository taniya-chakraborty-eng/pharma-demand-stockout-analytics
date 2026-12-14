# Put the dashboard online for free (Streamlit Community Cloud)

Author: Taniya Chakraborty

This gives you a public link (something like `https://<your-app-name>.streamlit.app`) that anyone can open
in a browser, on a laptop or a phone. Nothing needs to be installed by the person who opens it.
Streamlit Community Cloud is free for public GitHub repositories.

Streamlit changes its website from time to time. If a button below has a slightly different name,
look for the closest match; where I am not sure of the exact name, both likely names are given.

## Before you start (one-time check)
1. The repository must be **public** on GitHub:
   `https://github.com/taniya-chakraborty-eng/pharma-demand-stockout-analytics`
2. These files must be pushed to the **main** branch (check on the GitHub page that you can see them):
   - `app.py`
   - `requirements.txt` (it must list `streamlit` and `plotly`)
   - `.streamlit/config.toml` (the navy theme; the folder name starts with a dot)
   - the folders `cleaned_data/` and `sql_outputs/` with their `.csv` files
3. Optional: test on your Mac first. In Terminal, inside the project folder:
   ```bash
   source .venv/bin/activate
   pip install -r requirements.txt
   streamlit run app.py
   ```
   A browser tab opens at `http://localhost:8501`. Press `Ctrl + C` in Terminal to stop it.

## Deploy (about 5 minutes)
1. Open **https://share.streamlit.io** in your browser.
2. Click **Sign in** (or **Continue with GitHub**) and sign in with the same GitHub account that owns the repo.
   The first time, GitHub asks you to **Authorize** Streamlit; accept it.
3. If Streamlit asks for a few profile details the first time, fill them in and continue.
4. Click the button to make a new app. It is called **Create app** or **New app** (top right).
   If it then asks what kind of app, choose the option to deploy **from a GitHub repository**
   (not a template).
5. Fill in the form:
   - **Repository:** `taniya-chakraborty-eng/pharma-demand-stockout-analytics`
   - **Branch:** `main`
   - **Main file path:** `app.py`
   - **App URL** (if shown): pick a short name, for example `pharma-stockout-analytics`.
     This becomes your link: `https://pharma-stockout-analytics.streamlit.app`.
   - If there is an **Advanced settings** option with a Python version, choose **3.11** (or leave the default).
6. Click **Deploy**. The first build takes 2–5 minutes while it installs the packages. You will see a log;
   when it finishes, the dashboard opens.

## Get the link
- The address in your browser's address bar is your public link. Copy it.
- Open it in a private / incognito window to check that it works for someone who is not signed in.
- On your phone, open the same link to check it looks fine (the charts stack one below the other).
- Note: if nobody opens the app for several days, Streamlit may put it to sleep. The page then shows a button
  to wake it up (it may say **Yes, get this app back up!** or similar); it takes about a minute. Open the
  link yourself the day before an interview.

## Put the link in the README
1. On GitHub, open `README.md` and click the pencil icon (**Edit this file**).
2. Find the line `Live link: (add after deploying on share.streamlit.io)` and replace it with, for example:
   ```markdown
   **Live link:** https://pharma-stockout-analytics.streamlit.app
   ```
3. Click **Commit changes**. (Optional: add a badge at the top of the README:
   `[![Open in Streamlit](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://pharma-stockout-analytics.streamlit.app)`)

## Put the link in your resume and LinkedIn
- Resume, under the project title: `Live dashboard: pharma-stockout-analytics.streamlit.app | Code: github.com/taniya-chakraborty-eng/pharma-demand-stockout-analytics`
- In the project bullet you can say: "Built an interactive Streamlit + Plotly dashboard (deployed on Streamlit Community Cloud)".
- LinkedIn: Profile → **Add profile section** → **Projects** (or **Featured** → **Add a link**) and paste the link.

## Updating the app later
Every time you push a change to `main` on GitHub, the app updates by itself within a minute or two.
If it does not, open https://share.streamlit.io, find your app, and use its menu (⋮) to **Reboot** it.

## If something goes wrong
- **"ModuleNotFoundError"** in the log: a package is missing from `requirements.txt`. Add it, push, and the app rebuilds.
- **"FileNotFoundError" for a `.csv`**: the CSV folders were not pushed. Check that `cleaned_data/` and
  `sql_outputs/` are visible on GitHub.
- **The Forecast tab says "Run forecast_demand.py to generate forecasts"**: this is normal until the
  `forecast_outputs/` CSV files are generated and pushed to GitHub.
- **Repository not in the list:** make sure the repo is public, or use the option to paste the GitHub URL
  of `app.py` directly if the form offers it.
