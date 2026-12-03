# Using the kit with Claude: a walkthrough

The student page has the full walkthrough with screenshots: https://ledger-lab-columbia.vercel.app/tutorial.html (source: `site/tutorial.html`, images in `site/tutorial/`).

In short:

1. In Ledger Lab, click **Download the kit** (or use `site/example-kit.zip`). Don't unzip it.
2. In the Claude app, turn on **Settings → Capabilities → Code execution and file creation**. Use a normal chat; incognito chats can't open zip files.
3. Attach the zip to a new chat and send: *Unzip this, read START-HERE.md, and run the use-this-method skill with me.*
4. Answer about eight questions, one at a time: your problem, your data, your baseline, what counts as worth it, and whether each key assumption holds for you. Rough descriptions are enough; never paste confidential or personal data.
5. Correct the summary the skill writes before it decides.
6. Keep the four files it writes: `decision.md` (go, go with changes or no-go), `pilot.md`, `reuse-note.md` and `answers.md`. Check the ledger items it names against the paper.

In Claude Code: unzip, open the `transfer-kit` folder and type `/use-this-method`.

What the recorded session shows about the ledger:

- Each requirement and risk comes with a ledger id and status.
- When a kit number mattered, the skill traced it to the ledger item it cites (it found the transfer card's "about 10–15% less error" is not in the claim cited).
- When the ledger did not cover a question, it opened the paper itself. The ledger is a map of the paper and code, used next to them.

The session used the class example kit and a made-up problem (hospital length of stay, Hospital A to Hospital B). It ended with **go with changes**.
