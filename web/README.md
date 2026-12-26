# Dashboard

The web page that `zri serve` shows, in React and TypeScript. Its [specification](../docs/features/F09-dashboard.md) and the [API](../docs/features/F08-backend.md) that it uses are in Japanese.

## Build

This needs [Node.js](https://nodejs.org/) 22 or later. Run the commands in this folder.

```sh
npm ci
npm run build   # writes the page to host/zri/web, where zri serve looks for it
```

Restart `zri serve` after each build, because it reads the files only once.

## Develop

`npm run dev` shows changes at once. It passes the requests of the page on to a `zri serve` on its default port, 8243.

```sh
npm run check   # types
npm test        # parts of the page, without a browser
npm run e2e     # the built page in a real browser, with zri serve
```

Before the first `npm run e2e`, install the browser with `npx playwright install chromium --only-shell`. These tests need Python 3.12 or later, but no firmware. If Python is not `python3`, or only in WSL2, name the command in `ZRI_PYTHON`:

```powershell
$env:ZRI_PYTHON = "wsl -d Ubuntu-24.04 -- python3"
npm run e2e
```
