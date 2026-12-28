# browser-test

Trial build of unmodified Chromium (Windows x64) on free GitHub-hosted machines.

One job may run for 6 hours at most, and Chromium takes far longer, so the build is a chain:

1. `prepare` downloads the sources, runs `gn gen` and stores two archives: the sources (once) and the build folder.
2. Each `stage` restores both, compiles until its time is up, stops the build cleanly and stores the build folder for the next one.
3. The stage that finishes the build checks that the browser starts, then stores the portable version and the installer as `chromium-win-x64`.

Settings are in `trial.json`; build flags are in `args.gn`. Pushing a change to either of them to `main` starts a build.

To continue a run that broke, set `resume_run` to its id, `resume_checkpoint` to the last good `checkpoint-N`, and `source_run` to the run that has the `source` artifact. Leave the version and `args.gn` as they were.

Every job summary shows time, free disk space and peak memory.
