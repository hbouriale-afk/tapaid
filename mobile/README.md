# TapAid mobile app (iOS + Android)

React Native + Expo (SDK 58), TypeScript. The caregiver app: sign in, see bracelet alerts sorted by the agent's
triage label, approve the agent's decision or change the label, send sample alerts, open the monitoring board.
It talks to TapAid Core (`../app`) with a Bearer token kept in the phone's secure storage.

```bash
npm install
EXPO_PUBLIC_API_URL=https://YOUR-APP.onrender.com npx expo start   # scan the QR code with Expo Go
npm test            # Jest unit tests (src/__tests__)
npx tsc --noEmit    # typecheck
```

- `App.tsx`: screens (sign in, queue, incident card)
- `src/logic.ts`: pure helpers (unit-tested)
- `src/api.ts`: calls to the server
- `src/storage.ts`: secure storage for the server address and token
