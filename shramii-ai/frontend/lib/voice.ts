"use client";

/**
 * Browser-native Voice Simulation utilities (Web Audio DTMF/ringtone + Web Speech TTS/STT).
 * Runs locally in the browser with zero external telephony or paid API keys.
 */

const DTMF_FREQS: Record<string, [number, number]> = {
  "1": [697, 1209],
  "2": [697, 1336],
  "3": [697, 1477],
  "7": [852, 1209],
};

function getAudioCtx(): AudioContext | null {
  if (typeof window === "undefined") return null;
  const Ctx = window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (!Ctx) return null;
  return new Ctx();
}

export function playDtmfTone(key: string, durationMs = 150): void {
  const freqs = DTMF_FREQS[key];
  const ctx = getAudioCtx();
  if (!freqs || !ctx) return;

  try {
    const now = ctx.currentTime;
    const gain = ctx.createGain();
    gain.gain.setValueAtTime(0.06, now);
    gain.gain.exponentialRampToValueAtTime(0.001, now + durationMs / 1000);
    gain.connect(ctx.destination);

    freqs.forEach((f) => {
      const osc = ctx.createOscillator();
      osc.type = "sine";
      osc.frequency.setValueAtTime(f, now);
      osc.connect(gain);
      osc.start(now);
      osc.stop(now + durationMs / 1000);
    });
    setTimeout(() => ctx.close().catch(() => {}), durationMs + 50);
  } catch {
    // Ignore audio context autoplay restrictions
  }
}

export function playRingTone(durationMs = 450): void {
  const ctx = getAudioCtx();
  if (!ctx) return;
  try {
    const now = ctx.currentTime;
    const gain = ctx.createGain();
    gain.gain.setValueAtTime(0.04, now);
    gain.gain.exponentialRampToValueAtTime(0.001, now + durationMs / 1000);
    gain.connect(ctx.destination);

    [440, 480].forEach((f) => {
      const osc = ctx.createOscillator();
      osc.type = "sine";
      osc.frequency.setValueAtTime(f, now);
      osc.connect(gain);
      osc.start(now);
      osc.stop(now + durationMs / 1000);
    });
    setTimeout(() => ctx.close().catch(() => {}), durationMs + 50);
  } catch {
    // Ignore audio context autoplay restrictions
  }
}

export function stopSpeaking(): void {
  if (typeof window !== "undefined" && "speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
}

export function speakText(
  text: string,
  options?: {
    lang?: "en-IN" | "hi-IN";
    rate?: number;
    onStart?: () => void;
    onEnd?: () => void;
  }
): Promise<void> {
  return new Promise((resolve) => {
    if (typeof window === "undefined" || !("speechSynthesis" in window) || !text.trim()) {
      options?.onEnd?.();
      resolve();
      return;
    }

    try {
      window.speechSynthesis.cancel();
      const utterance = new SpeechSynthesisUtterance(text);
      const targetLang = options?.lang || "en-IN";
      utterance.lang = targetLang;
      utterance.rate = options?.rate ?? 1.03;

      const voices = window.speechSynthesis.getVoices();
      const preferred =
        voices.find((v) => v.lang.toLowerCase() === targetLang.toLowerCase()) ||
        voices.find((v) => v.lang.toLowerCase().startsWith(targetLang.slice(0, 2).toLowerCase()));
      if (preferred) {
        utterance.voice = preferred;
      }

      let settled = false;
      const done = () => {
        if (settled) return;
        settled = true;
        options?.onEnd?.();
        resolve();
      };

      utterance.onstart = () => options?.onStart?.();
      utterance.onend = done;
      utterance.onerror = done;

      // Safety timeout so campaign never stalls if browser speechSynthesis stalls
      const safetyMs = Math.min(14000, Math.max(3500, text.length * 85));
      setTimeout(done, safetyMs);

      window.speechSynthesis.speak(utterance);
    } catch {
      options?.onEnd?.();
      resolve();
    }
  });
}

export interface SpeechRecognitionHandle {
  stop: () => void;
}

export function isSpeechRecognitionSupported(): boolean {
  if (typeof window === "undefined") return false;
  const w = window as unknown as {
    SpeechRecognition?: unknown;
    webkitSpeechRecognition?: unknown;
  };
  return Boolean(w.SpeechRecognition || w.webkitSpeechRecognition);
}

export function startListening(params: {
  lang: "en-IN" | "hi-IN";
  onInterim: (text: string) => void;
  onFinal: (text: string) => void;
  onError: (message: string) => void;
  onEnd: () => void;
}): SpeechRecognitionHandle | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as {
    SpeechRecognition?: new () => {
      lang: string;
      interimResults: boolean;
      maxAlternatives: number;
      continuous: boolean;
      onresult: ((ev: { results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal: boolean }> }) => void) | null;
      onerror: ((ev: { error: string }) => void) | null;
      onend: (() => void) | null;
      start: () => void;
      stop: () => void;
    };
    webkitSpeechRecognition?: new () => {
      lang: string;
      interimResults: boolean;
      maxAlternatives: number;
      continuous: boolean;
      onresult: ((ev: { results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal: boolean }> }) => void) | null;
      onerror: ((ev: { error: string }) => void) | null;
      onend: (() => void) | null;
      start: () => void;
      stop: () => void;
    };
  };

  const Rec = w.SpeechRecognition || w.webkitSpeechRecognition;
  if (!Rec) {
    params.onError("Speech recognition is not supported in this browser. Try Chrome or Edge, or type below.");
    params.onEnd();
    return null;
  }

  const recognition = new Rec();
  recognition.lang = params.lang;
  recognition.interimResults = true;
  recognition.maxAlternatives = 1;
  recognition.continuous = false;

  let finalTranscript = "";
  recognition.onresult = (event) => {
    let interim = "";
    for (let i = 0; i < event.results.length; i++) {
      const res = event.results[i];
      const text = res[0]?.transcript || "";
      if (res.isFinal) {
        finalTranscript += (finalTranscript ? " " : "") + text;
      } else {
        interim += text;
      }
    }
    if (interim) params.onInterim(interim);
    if (finalTranscript) params.onFinal(finalTranscript.trim());
  };

  recognition.onerror = (ev) => {
    params.onError(`Microphone error: ${ev.error}`);
  };

  recognition.onend = () => {
    params.onEnd();
  };

  recognition.start();
  return {
    stop: () => {
      try {
        recognition.stop();
      } catch {
        // Ignore stop errors
      }
    },
  };
}
