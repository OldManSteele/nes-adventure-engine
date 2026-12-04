# Overscan test results
Copy this file to `test_harness/hardware/results/<date>-overscan-<television>.md`, one copy per television (R49.20). The checklist is `test_harness/hardware/overscan-checklist.md`.

| Field | Value |
|---|---|
| Date | YYYY-MM-DD |
| Tester | name |
| ROM build identifier | first 12 characters of the ROM SHA-256, and the commit of the sources |
| ROM SHA-256 | `shasum -a 256 build/overscan/overscan.nes` |
| Television model and size | brand, model, size in inches, CRT or flat panel |
| Input | composite (or the other connection used) |
| Console | for example NES-001 (NTSC front-loader) |
| Cartridge | for example Everdrive N8 Pro, and its OS version if shown |
| Picture settings, if known | zoom, wide, overscan, "screen fit" or similar; value, or "none found" |

## Result
| Side | Hidden (pixels; the inset of the first complete frame) |
|---|---|
| Top (rows) | |
| Bottom (rows) | |
| Left (columns) | |
| Right (columns) | |

| Question | Answer |
|---|---|
| Is the yellow rectangle (bad case) complete on all four sides? | yes / no, which side |
| Is the cyan rectangle (title safe) complete on all four sides? | yes / no, which side |
| Photo file name | |
| Notes | doubts, flicker, corners cut off, the picture setting changed, and so on |
