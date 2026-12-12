# Canvas submission · TapAid

1. **Figma prototype** (anyone with the link can view): FIGMA_LINK
2. **Public repository:** https://github.com/hbouriale-afk/tapaid
3. **Hosted app:** https://hiba20004-tapaid.hf.space
   (the caregiver screen; it also works on a phone browser. The iOS/Android app in `mobile/` runs in Expo Go, see README.)
   - **Android app (APK):** https://github.com/hbouriale-afk/tapaid/raw/main/android/TapAid.apk → open the downloaded file on an
     Android phone (allow "install unknown apps" when asked). It pairs with the bracelet over Bluetooth.
4. **Pipeline:** not included in this submission. Unit tests (34 server + 7 mobile) run with `python -m pytest -v`
   and `cd mobile && npm test`; the README explains how. Render redeploys automatically on every push to `main`.
5. **Eval result (E1, 5 runs):** https://hiba20004-tapaid.hf.space/eval → **X / 5 passed**, with all 5 runs in a table.
   Screenshot: docs/eval-e1.png
6. **Monitoring board:** https://hiba20004-tapaid.hf.space/monitor (public, no login; raw data at /api/kpis)
   - Technical KPI: alert ingest time (p95, last 24 h). Worry if above 1000 ms (on 2G the bracelet could time out).
   - Agent KPI: caregiver approval of the agent's triage (last 7 days). Worry if below 70%.
7. **Notes for testing**
   - The app is on Render's free plan: the first visit after 15 idle minutes takes up to ~1 minute to wake up.
   - Caregiver login: user `DEMO_USER_VALUE`, password `DEMO_PASSWORD_VALUE` (a test account for graders only).
   - After signing in, press any button under **"Try it without a bracelet"** to send a sample alert.
     Good sequence: **Real fall (lying still)** → urgent + "phone emergency services";
     **Fall, then got up** → needs check; **Fall cancelled** → likely false alarm; **High heart rate** → urgent.
     The agent's decision appears within a few seconds.
   - Press **Approve** or pick another label and **Change label**: this feeds the agent KPI on /monitor.
   - Each sample alert also feeds the technical KPI (ingest time) on /monitor.
   - Signed in, you can re-run the eval yourself on /eval (**Run eval now**, about 30 s).
   - The demo database resets on every deploy, so the board may show "No data yet" until you send an alert.
