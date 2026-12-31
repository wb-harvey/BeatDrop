#pragma once
// Fixed-input test mode, for comparing pictures between renderers and builds.
//
// With the environment variable BEATDROP_FIXED_INPUT set (to any value):
//   - time advances by exactly 1/60 s per frame, whatever the real frame rate;
//   - the sound is a built-in test signal, a function of the frame number,
//     and what the sound card plays is ignored;
//   - the random number generators start from fixed seeds.
// Frame N then shows the same picture on every run: frame 480 is 8000 ms in.
// BEATDROP_DX11_DUMP_FRAMES ("60,240,480") names the frames that
// BEATDROP_DX11_DUMP saves; without it every 120th frame is saved.
// Normal use is not affected: without the variable nothing here does anything.
#include <windows.h>
#include <math.h>

inline bool BeatDropFixedInput()
{
    static const bool on = GetEnvironmentVariableW(L"BEATDROP_FIXED_INPUT", nullptr, 0) != 0;
    return on;
}

// The test signal for one frame: `count` samples per channel, signed 8-bit
// stored in bytes, as the visualizer takes them. A 110 Hz tone that pulses
// twice a second (the beat), a steady 440 Hz tone, and a 3520 Hz tone that
// swells every four seconds, so that bass, mid and treble all move.
inline void BeatDropFixedSound(unsigned int frame, unsigned char* left, unsigned char* right, int count)
{
    const double rate = 44100.0, perFrame = rate / 60.0, twoPi = 6.283185307179586;
    for (int i = 0; i < count; i++)
    {
        const double t = (frame * perFrame + i) / rate;
        const double beat = exp(-6.0 * (t * 2.0 - floor(t * 2.0)));
        const double swell = 0.5 + 0.5 * sin(twoPi * t / 4.0);
        const double l = 0.55 * beat * sin(twoPi * 110.0 * t) + 0.25 * sin(twoPi * 440.0 * t) + 0.15 * swell * sin(twoPi * 3520.0 * t);
        const double r = 0.55 * beat * sin(twoPi * 110.0 * t + 0.6) + 0.25 * sin(twoPi * 554.0 * t) + 0.15 * swell * sin(twoPi * 3520.0 * t + 1.1);
        left[i] = static_cast<unsigned char>(static_cast<signed char>(l * 120.0));
        right[i] = static_cast<unsigned char>(static_cast<signed char>(r * 120.0));
    }
}
