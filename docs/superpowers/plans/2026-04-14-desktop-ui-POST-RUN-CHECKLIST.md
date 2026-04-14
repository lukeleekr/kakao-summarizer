# Desktop UI Post-Run Checklist

1. Launch `uv run python app.py` with a real `DEEPSEEK_API_KEY`, run a full summary end-to-end, and verify Open HTML + Reveal in Finder work.
2. During a Summarizing stage, click Cancel; verify a clean return to the form plus a toast.
3. Test the custom prompt with (a) Append mode + Korean addendum, (b) Replace mode + English translation instruction.
4. Run `./build.sh` once `assets/icon.png` is supplied; verify `dist/Kakao Summarizer.app` launches correctly via double-click.
