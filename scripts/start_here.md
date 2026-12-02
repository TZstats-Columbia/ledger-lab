# Welcome to Ledger Lab

## [Open Ledger Lab]({{APP_URL}})

Click the link above. The app opens in a new browser tab. You don't need to touch any code.

- If the new tab shows an error, the app is still starting. Wait a few seconds and reload it.
- The same link is printed in the terminal below, and VS Code may also show an **Open in Browser** button in the corner.
- Keep the port private. Don't click **Make Public**: anyone with a public link could use your API key.

## Then, in the app

1. **Check your key.** The badge at the top should read *key from Codespace secret*. Click **Check key**. If it reads *no key*, paste a key in the box at the top: Groq (free plan), OpenAI, Anthropic, Gemini or OpenRouter. All but Groq's free plan bill your account.
2. **Build the class example.** The *New paper* form is already filled in with the class paper and its code. Click **Build the ledger**. That is the last click. For another paper, click **Clear the example** and give an arXiv link or a PDF, plus the GitHub link to the authors' code or a zip of it.
3. **Watch it run.** Six steps light up: read the paper, read the code, run checks, attack, settle, package. The activity feed says what each part produced, and a short card explains each stage when it finishes. About 6 minutes on one key.
4. **Take the kit.** Read the transfer card, the reuse checklist and the code map in their tabs, or click **Download the kit** for everything as a zip.
5. **Optional:** the **Test it** tab measures whether the ledger helps. It usually needs a second day or a second key.

## If something stops

- **"Paused" or "out of quota".** Today's free Groq budget ran out. Your progress is saved. Click **Resume the build** after the daily reset.
- **"Pausing for rate limits" in the feed.** This is normal. A model hit its per-minute limit, so the run waits a few seconds or moves to another model.
- **The Codespace stopped.** Codespaces stop after about 30 idle minutes. Reopen it from <https://github.com/codespaces>. The app restarts by itself and your projects are still there.
- **The app tab shows an error.** Wait a few seconds and reload it. The app may still be starting.

The student guide is at <https://ledger-lab-columbia.vercel.app>. The full documentation is in `README.md`.
