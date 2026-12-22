# RAG Mobile

Standalone Expo React Native client for the RAG platform.

## Foundation

- Expo SDK 58 stable line, React Native 0.88, React 19.3.
- Expo Router routes live under `src/app`.
- TanStack Query is reserved for server state; Zustand is reserved for ephemeral client UI state.
- Root npm workspace includes `apps/*` only. Python packages remain managed by `uv`.

## Commands

Run from the repository root after a supported Node.js 22.13+ environment and dependencies are available:

```bash
npm install
npm run mobile:start
npm run mobile:ios
npm run mobile:android
npm run mobile:web
```

The commands are documented only; they have not been run in the current no-runtime phase.

## API integration gates

- Configure `EXPO_PUBLIC_RAG_API_URL` locally from `.env.example`. This value is public configuration, never a secret.
- Do not implement login until native OAuth Authorization Code + PKCE, redirect URI, issuer/audience and refresh behavior are approved.
- Do not enable document upload until upload completion and document-list contracts are published.
- Do not enable chat until SSE payload schemas and a React Native-compatible incremental streaming transport are agreed and validated.
- Never send tenant IDs from the app. The backend derives tenant context from verified identity.
- Store future credentials only in platform secure storage; never in AsyncStorage or public Expo variables.

The visible screens are intentionally non-connected placeholders. No API requests are made by the screens.
