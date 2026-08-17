---
name: playwright-cli
description: Use when validating the local web app, browser interactions, copy buttons, or persistence with Playwright CLI.
---

# Playwright CLI

Use this skill to check the frontend in a real browser.

- Open the app with `playwright-cli open http://localhost:5173`.
- Use `snapshot` to inspect refs before clicking or typing.
- Use `click`, `fill`, `type`, `press`, and `goto` for interaction.
- Use `localstorage-*` commands to verify persistence behavior.
- Use `screenshot` when a visual check is needed.
- Close the browser when done with `playwright-cli close`.
- Prefer this over manual guessing when validating UI state, copy actions, and reload behavior.
