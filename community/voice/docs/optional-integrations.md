# Optional integrations

Both integrations are off by default. Merge the sections you want into the local `settings.json` next to the Python modules. In a source checkout this is `src/settings.json`. Keep local settings out of version control. Replace the fictional examples, then set the corresponding `enabled` value to `true`. The helpers reread the settings on each request.

```json
{
  "rgb": {
    "enabled": false,
    "devices": ["Sample Lights"]
  },
  "game_diagnostics": {
    "enabled": false,
    "aliases": ["my game", "test game"],
    "log_pattern": "~/example-logs/sample-*.log"
  }
}
```

## Solid colors with OpenRGB

Use this option only if you already use OpenRGB successfully on Linux. The `openrgb` executable must be on your PATH and each selected controller must support Static mode. Use exact display names from OpenRGB. Choose unique names starting with a letter. Duplicate and partial matches cancel the operation. OpenRGB may detect additional hardware during discovery. Only configured names receive color commands.

Say “Hey Computer, change my RGB to blue” to change all listed controllers immediately. The supported colors are blue, red, green, white, yellow, purple, orange, cyan, pink, teal, magenta, amber, light blue and warm white. “Turn my RGB off” sends black. The helper never saves profiles. A spoken confirmation means the CLI accepted the command. Check the lights for the actual result. A failed operation could have partially changed some controllers.

## Game log checks

Choose a trusted local log directory and an absolute path or one starting with `~/`. You can name one file or use a filename pattern ending in `.log` or `.txt`. The helper skips symbolic links, pipes and subdirectories. Choose a narrow pattern for one game. All aliases refer to that same pattern.

Say “Hey Computer, my game crashed” or “Why did test game freeze?” using a configured alias. The helper reads up to the final 128 KiB of the most recently modified matching regular file. It reports known error categories only when the file was updated within the past hour. A marker may predate the latest run. It cannot establish the cause of a crash or tell whether a game is running.

The returned summary contains fixed categories and an approximate age. It omits raw lines, paths and aliases. The helper does not start processes or modify files. The module name `pengvin_report` is retained for compatibility with the voice router.

## Test without devices

From the project root run `python3 -m unittest discover -s tests -p test_optional.py`. Tests use temporary logs and mock all OpenRGB calls.
