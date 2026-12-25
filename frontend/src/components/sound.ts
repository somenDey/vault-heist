// The game's sounds, made by the browser as they play, so there is nothing to download.
// Off until the player switches them on. The choice is remembered.

import { useSyncExternalStore } from 'react'

const SOUND_KEY = 'vault-heist.sound'
const listeners = new Set<() => void>()
let context: AudioContext | undefined

function soundOn(): boolean {
  return localStorage.getItem(SOUND_KEY) === 'on'
}

export function useSound(): boolean {
  return useSyncExternalStore((onChange) => {
    listeners.add(onChange)
    return () => listeners.delete(onChange)
  }, soundOn)
}

export function toggleSound(): void {
  if (soundOn()) localStorage.removeItem(SOUND_KEY)
  else localStorage.setItem(SOUND_KEY, 'on')
  for (const listener of listeners) listener()
  play('hello')
}

/** One note that fades out.
 * @param wait seconds before it starts
 * @param glideTo the pitch it slides to, if it slides */
function note(
  audio: AudioContext,
  pitch: number,
  wait: number,
  length: number,
  { wave = 'triangle' as OscillatorType, volume = 0.07, glideTo = pitch } = {},
): void {
  const oscillator = audio.createOscillator()
  const gain = audio.createGain()
  const start = audio.currentTime + wait
  oscillator.type = wave
  oscillator.frequency.setValueAtTime(pitch, start)
  oscillator.frequency.exponentialRampToValueAtTime(glideTo, start + length)
  gain.gain.setValueAtTime(volume, start)
  gain.gain.exponentialRampToValueAtTime(0.0001, start + length)
  oscillator.connect(gain).connect(audio.destination)
  oscillator.start(start)
  oscillator.stop(start + length)
}

const SOUNDS = {
  hello: (audio) => [440, 660].forEach((pitch, i) => note(audio, pitch, i * 0.09, 0.16)),
  /** One syllable of Gus mumbling. */
  mumble: (audio) =>
    note(audio, 105 + Math.random() * 50, 0, 0.07, { wave: 'sawtooth', volume: 0.035 }),
  jump: (audio) => note(audio, 180, 0, 0.28, { volume: 0.12, glideTo: 620 }),
  /** The door creaks, then a little fanfare. The waits match the win screen's animation. */
  won: (audio) => {
    note(audio, 90, 0.7, 0.5, { wave: 'square', volume: 0.05, glideTo: 50 })
    ;[523, 659, 784, 1047].forEach((pitch, i) => note(audio, pitch, 1.4 + i * 0.11, 0.35))
  },
  /** A siren. */
  caught: (audio) =>
    [0, 0.32, 0.64].forEach((wait) => {
      note(audio, 620, wait, 0.16, { wave: 'square', volume: 0.04 })
      note(audio, 470, wait + 0.16, 0.16, { wave: 'square', volume: 0.04 })
    }),
} satisfies Record<string, (audio: AudioContext) => void>

export function play(sound: keyof typeof SOUNDS): void {
  if (!soundOn()) return
  try {
    context ??= new AudioContext()
    void context.resume()
    SOUNDS[sound](context)
  } catch {
    // No sound device, or the browser won't allow it. The game works without.
  }
}
