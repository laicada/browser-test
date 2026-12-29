# browser-test

Zentrix, a browser built from Chromium, for Windows x64. Built on free GitHub-hosted machines.

Our changes to Chromium are in `patches/zentrix.patch`. Every stage applies them to the original sources.

One job may run for 6 hours at most, and Chromium takes far longer, so the build is a chain:

1. `prepare` downloads the sources, runs `gn gen` and stores two archives: the sources (once) and the build folder.
2. Each `stage` restores both, compiles until its time is up, stops the build cleanly and stores the build folder for the next one.
3. The stage that finishes the build checks that the browser starts, then stores the portable version and the installer as `zentrix-win-x64`, and pictures of its window as `look`.

Settings are in `trial.json`; build flags are in `args.gn`. Pushing a change to either of them starts a build. To build a change of the patch, start from the last finished run: set the three fields below and push.

To continue a run that broke, set `resume_run` to its id, `resume_checkpoint` to the last good `checkpoint-N`, and `source_run` to the run that has the `source` artifact. Leave the version and `args.gn` as they were. Sources and finished build folders are kept for 30 days.

Pushing a change of `look.json` (a run and the name of its artifact) or `scripts/look.py` takes the pictures again without a build.

Every job summary shows time, free disk space and peak memory.
