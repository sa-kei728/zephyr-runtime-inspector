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

`npm run e2e` takes about two minutes. Most of it is the test of a firmware with many values, which runs alone after the others because it measures times. After you change how the page draws or updates values, run that test with the real limits. It takes about 12 minutes, and nothing else should run on the computer:

```sh
ZRI_LARGE_MINUTES=10 npx playwright test --project=large --no-deps
```

Before the first `npm run e2e`, install the browser with `npx playwright install chromium --only-shell`. These tests need Python 3.12 or later, but no firmware. To test an unpacked release instead of `host/`, name its folder in `ZRI_HOST_DIR`. If Python is not `python3`, or only in WSL2, name the command in `ZRI_PYTHON`:

```powershell
$env:ZRI_PYTHON = "wsl -d Ubuntu-24.04 -- python3"
npm run e2e
```

## Pictures of the documents

`npm run screenshots` takes the pictures in `docs/images/` again. It takes about a minute. It needs the browser of `npm run e2e`, and the demo in QEMU as in the Quick Start of the [README](../README.md#quick-start). Start `zri serve` from the clone in the folder `host`, with a new file for the history, so that the pictures show no folder of yours:

```sh
python3 -m zri serve 127.0.0.1 --elf ~/zri-qemu/zephyr/zephyr.elf --history /tmp/zri-demo.sqlite
```

Look at the pictures before you commit them.

## Release

The archive has the Host and the built page, and needs only Python. To see what is in it, run `python3 scripts/make_release.py v0.0.0` in the repository after a build. It writes `build/zri-v0.0.0.zip`.

[docs/releases/README.md](../docs/releases/README.md) says how to release it, and how to make the notes of a release.
