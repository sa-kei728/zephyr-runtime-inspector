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

Before the first `npm run e2e`, install the browser with `npx playwright install chromium --only-shell`. These tests need Python 3.12 or later, but no firmware. To test an unpacked release instead of `host/`, name its folder in `ZRI_HOST_DIR`. If Python is not `python3`, or only in WSL2, name the command in `ZRI_PYTHON`:

```powershell
$env:ZRI_PYTHON = "wsl -d Ubuntu-24.04 -- python3"
npm run e2e
```

## Release

The archive has the Host and the built page, and needs only Python. To see what is in it, run `python3 scripts/make_release.py v0.0.0` in the repository after a build. It writes `build/zri-v0.0.0.zip`.

To release, push a tag such as `v0.1.0` that points to a commit on `main`:

```sh
git tag v0.1.0
git push origin v0.1.0
```

GitHub Actions runs every test and then makes a draft of the release. Check it on GitHub, and publish it there.
