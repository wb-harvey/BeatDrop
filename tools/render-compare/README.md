# render-compare

Renders presets on two BeatDrop renderers with identical input and compares the pictures.
It is a test tool for renderer and shader-compiler changes: a preset that draws differently
on Direct3D 9 and Direct3D 11 shows up as a number, not as an impression.

## How it works

BeatDrop has a fixed-input test mode (`vis_milk2/fixed_input.h`). With the environment
variable `BEATDROP_FIXED_INPUT` set:

- time advances by exactly 1/60 s per frame, whatever the real frame rate;
- the sound is a built-in test signal computed from the frame number (a 110 Hz tone
  pulsing twice a second, a steady 440 Hz tone and a 3520 Hz tone that swells every four
  seconds), and what the sound card plays is ignored;
- the random number generators start from fixed seeds, and a `sampler_randNN` texture is
  chosen by its number.

Frame N then shows the same picture on every run. `BEATDROP_DX11_DUMP=<folder>` saves
frames as PNG, and `BEATDROP_DX11_DUMP_FRAMES=6,60,300` names which ones. Without
`BEATDROP_FIXED_INPUT` none of this does anything.

## Use

    python render_compare.py --beatdrop C:\copy\of\BeatDrop --presets C:\copy\of\BeatDrop\BeatDrop Resources\presets --out C:\results --limit 100

- `--beatdrop` must be a **copy** of the BeatDrop folder: `beatdrop.ini` is rewritten while
  a preset runs (startup preset, preset lock) and put back afterwards.
- `--presets` is a folder of `.milk` files or a text file with one path per line.
- `--frames 6,60,300` (the default) saves 0.1 s, 1 s and 5 s.
- `--renderers dx9,dx11` (the default) picks the two renderers.
- The windows open on a hidden desktop; `--visible` shows them instead.

Needs Python 3.8 or newer with Pillow (`pip install pillow`), on Windows.

## Results

- `result.csv`: per preset and frame, the average and the largest difference per colour
  channel on a 0 to 255 scale.
- `frames/NNN-fF-renderer.png`: every saved frame.
- `sheet-N.png`: contact sheets of the last frame, one column per renderer.

## Reading the numbers

- **An early frame (6) is the strict test.** Feedback has had no time to amplify rounding,
  so a visible difference there is a real difference between the renderers.
- **Late frames drift in feedback-heavy presets.** A preset that feeds each frame into the
  next and amplifies edges turns a one-level rounding difference into a different picture
  within a few seconds. Both renderers are then right; compare an early frame.
- A preset that reads a shader variable it never sets differs for its own reasons:
  Direct3D 9 leaves whatever was in the register, Direct3D 11 gives zero.
