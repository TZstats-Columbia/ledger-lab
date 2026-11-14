# Welcome to Ledger Lab

**The app opens by itself** in a tab next to this page, about a minute after the Codespace starts. You don't need to touch any code.

- If VS Code asks whether you trust the authors of the files in this folder, click **Trust Folder & Continue**.
- For the app in a full browser tab, click the **Ledger Lab** link printed in the terminal below.
- If the app tab didn't open, open the **Ports** tab next to the terminal and click the globe icon next to port 8000.

## Then, in the app

1. **Check your key.** The badge at the top should read *key from Codespace secret*. Click **Check key**. If it reads *no key*, paste your Groq key in the box at the top.
2. **New paper.** Paste an arXiv link or upload the PDF, plus the GitHub link to the authors' code or a zip of it.
3. **Build ledger.** It takes about 12 minutes with one key. You can watch the log as it runs.
4. **Write the test.** Review and lock the questions in the Evaluate tab, then click **Answer and grade**.
5. **Try it** on your own problem.

## If something stops

- **"Paused" or "out of quota".** Today's free Groq budget ran out. Your progress is saved. Click the same step again after the daily reset.
- **"Resting" or "waiting" in the log.** This is normal. A model hit its per-minute limit, so the run waits a few seconds or moves to another model.
- **The Codespace stopped.** Codespaces stop after about 30 idle minutes. Reopen it from <https://github.com/codespaces>. The app restarts by itself and your projects are still there.
- **The app tab shows an error.** Wait a few seconds and reload it. The app may still be starting.

The student guide is at <https://ledger-lab-columbia.vercel.app>. The full documentation is in `README.md`.
