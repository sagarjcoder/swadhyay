import { useEffect, useRef, useState } from "react";
import { api, type Lang } from "./api";

function timingSummary(samples: number[]) {
  const sorted = [...samples].sort((a, b) => a - b);
  const n = sorted.length;
  if (!n) return null;
  return {
    count: n,
    median: Math.round((sorted[(n - 1) >> 1] + sorted[n >> 1]) / 2),
    p95: Math.round(sorted[Math.ceil(0.95 * n) - 1]),
  };
}

export function useVoice(
  onSentence: (message: string, detected?: string) => void,
) {
  const [state, setState] = useState("off");
  const [caption, setCaption] = useState("");
  const [muted, setMuted] = useState(false);
  const [failed, setFailed] = useState(false);
  // Only timing samples live in the tab. The existing 100 ms PCM frames are never retained.
  const [latencies, setLatencies] = useState<number[]>([]);
  const [interruptions, setInterruptions] = useState<number[]>([]);
  const audioStart = useRef<{ generation: number; start: number } | null>(null);
  const lastSpeech = useRef(0);
  const endOfTurn = useRef(0);
  const onset = useRef(0);
  const sentence = useRef(onSentence);
  const context = useRef<AudioContext | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const players = useRef(new Set<AudioBufferSourceNode>());
  const playAt = useRef(0);
  const complete = useRef(false);
  const join = useRef<((course: string, revision: number) => void) | null>(
    null,
  );
  const meter = useRef(0);
  const [connected, setConnected] = useState(false);
  const socket = useRef<WebSocket | null>(null);
  const generation = useRef(0);
  const connection = useRef(0);
  const latest = useRef(0);
  const greetingLanguage = useRef<Lang | undefined>(undefined);
  const retry = useRef<ReturnType<typeof setTimeout> | null>(null);
  const watchdog = useRef<ReturnType<typeof setTimeout> | null>(null);
  const noAudio = useRef<ReturnType<typeof setTimeout> | null>(null);
  const isMuted = useRef(false);
  const pending = useRef("");
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => {
    sentence.current = onSentence;
  });

  function interrupt() {
    generation.current++;
    if (noAudio.current) clearTimeout(noAudio.current);
    for (const source of players.current) {
      source.onended = null;
      source.stop();
    }
    players.current.clear();
    playAt.current = 0;
    complete.current = false;
    meter.current = 0;
    if (socket.current?.readyState === 1)
      socket.current.send('{"event":"cancel"}');
  }
  function stop() {
    connection.current++;
    join.current = null;
    setConnected(false);
    if (retry.current) clearTimeout(retry.current);
    if (watchdog.current) clearTimeout(watchdog.current);
    isMuted.current = false;
    onset.current = lastSpeech.current = endOfTurn.current = 0;
    interrupt();
    if (timer.current) clearTimeout(timer.current);
    pending.current = "";
    socket.current?.close();
    socket.current = null;
    stream.current?.getTracks().forEach((t) => t.stop());
    stream.current = null;
    void context.current?.close();
    context.current = null;
    setMuted(false);
    setState("off");
    setCaption("");
  }
  useEffect(() => {
    const hide = () => {
      if (document.hidden) stop();
    };
    document.addEventListener("visibilitychange", hide);
    window.addEventListener("pagehide", stop);
    return () => {
      stop();
      document.removeEventListener("visibilitychange", hide);
      window.removeEventListener("pagehide", stop);
    };
  }, []);
  function speak(revision: number, reply = false, language?: Lang) {
    if (language) greetingLanguage.current = language;
    const started = reply ? endOfTurn.current : 0;
    endOfTurn.current = 0;
    latest.current = revision;
    if (socket.current?.readyState !== 1) return;
    interrupt();
    const gen = generation.current;
    audioStart.current = started ? { generation: gen, start: started } : null;
    noAudio.current = setTimeout(() => {
      if (gen !== generation.current) return;
      interrupt();
      setState("listening");
      setFailed(true);
    }, 15000);
    setState("thinking");
    socket.current.send(
      JSON.stringify({
        event: "speak",
        id: generation.current,
        revision,
        language: greetingLanguage.current,
      }),
    );
  }
  async function start(
    id: string,
    revision: number,
    call = false,
    language?: Lang,
  ) {
    stop();
    greetingLanguage.current = language;
    const key = connection.current;
    latest.current = revision;
    setState("connecting");
    setFailed(false);
    try {
      const sound = new AudioContext({ sampleRate: 16000 });
      context.current = sound;
      await sound.resume();
      if (key !== connection.current) return;
      const mic = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true },
      });
      if (key !== connection.current) {
        mic.getTracks().forEach((t) => t.stop());
        return;
      }
      stream.current = mic;
      for (const track of mic.getAudioTracks()) {
        track.onended = () => {
          if (connection.current === key) {
            stop();
            setFailed(true);
          }
        };
      }
      await sound.audioWorklet.addModule("/recorder.js");
      if (key !== connection.current) return;
      const node = new AudioWorkletNode(sound, "recorder");
      sound
        .createMediaStreamSource(mic)
        .connect(node)
        .connect(sound.destination);
      let attempts = 0;
      let currentCourse = id;
      function queueAudio(buffer: AudioBuffer, gen: number, final: boolean) {
        if (gen !== generation.current || key !== connection.current) return;
        const source = sound.createBufferSource();
        source.buffer = buffer;
        source.connect(sound.destination);
        const time = Math.max(playAt.current, sound.currentTime + 0.012);
        playAt.current = time + buffer.duration;
        players.current.add(source);
        complete.current = final;
        source.onended = () => {
          players.current.delete(source);
          if (
            gen === generation.current &&
            !players.current.size &&
            complete.current
          ) {
            setState("listening");
          }
        };
        source.start(time);
        if (audioStart.current && audioStart.current.generation === gen) {
          const elapsed =
            performance.now() -
            audioStart.current.start +
            (time - sound.currentTime) * 1000;
          setLatencies((old) => [...old.slice(-99), elapsed]);
          audioStart.current = null;
        }
        setFailed(false);
        setState("speaking");
        if (noAudio.current) clearTimeout(noAudio.current);
        if (!final)
          noAudio.current = setTimeout(() => {
            if (gen !== generation.current) return;
            interrupt();
            setFailed(true);
            setState("listening");
          }, 8000);
      }
      function bargeIn() {
        const detected = onset.current;
        const playing = players.current.size > 0;
        interrupt();
        if (playing && detected) {
          const delay = performance.now() - detected;
          setInterruptions((old) => [...old.slice(-99), delay]);
        }
        onset.current = 0;
        setState("listening");
      }
      function measureFrame(data: ArrayBuffer) {
        if (isMuted.current) return;
        const pcm = new Int16Array(data);
        let energy = 0;
        for (const amplitude of pcm) energy += amplitude * amplitude;
        const rms = Math.sqrt(energy / pcm.length) / 32768;
        const now = performance.now();
        meter.current = Math.min(1, rms * 10);
        if (rms > 0.012) lastSpeech.current = now;
        // Interrupt sustained near speech locally. Server VAD still catches quieter voices.
        if (players.current.size && rms > 0.047) {
          if (onset.current) bargeIn();
          else onset.current = now - 100;
        } else onset.current = 0;
      }
      async function connect() {
        if (key !== connection.current || document.hidden) return;
        const auth = await api<{ ticket: string; url?: string }>(
          currentCourse ? "courses/" + currentCourse + "/voice" : "voice",
          {},
        );
        if (key !== connection.current || document.hidden) return;
        const ws = new WebSocket(
          auth.url || "ws://" + location.hostname + ":8001/voice",
        );
        socket.current = ws;
        watchdog.current = setTimeout(() => {
          if (socket.current === ws) ws.close();
        }, 12000);
        ws.onopen = () =>
          ws.send(
            JSON.stringify({
              ticket: auth.ticket,
              mode: call ? "call" : "inline",
            }),
          );
        ws.onclose = (event) => {
          if (key !== connection.current || socket.current !== ws) return;
          if (watchdog.current) clearTimeout(watchdog.current);
          interrupt();
          node.port.onmessage = null;
          setConnected(false);
          if (timer.current) clearTimeout(timer.current);
          if (pending.current) sentence.current(pending.current);
          if (key !== connection.current) return;
          pending.current = "";
          setCaption("");
          if (
            !document.hidden &&
            attempts < 2 &&
            event.code !== 1008 &&
            event.code !== 1000
          ) {
            attempts++;
            setState("connecting");
            retry.current = setTimeout(
              () =>
                void connect().catch(() => {
                  if (key === connection.current) {
                    stop();
                    setFailed(true);
                  }
                }),
              attempts * 700,
            );
          } else {
            stop();
            setFailed(true);
          }
        };
        ws.onmessage = async (event) => {
          if (key !== connection.current || socket.current !== ws) return;
          const x = JSON.parse(event.data);
          if (x.event === "ready") {
            if (watchdog.current) clearTimeout(watchdog.current);
            setFailed(false);
            setConnected(true);
            node.port.onmessage = (e) => {
              if (
                key !== connection.current ||
                socket.current !== ws ||
                isMuted.current
              )
                return;
              measureFrame(e.data);
              if (ws.readyState === 1 && ws.bufferedAmount < 64000)
                ws.send(e.data);
            };
            if (attempts) setState("listening");
            else speak(latest.current);
          } else if (
            isMuted.current &&
            (x.event.startsWith("transcript.") || x.event.startsWith("vad."))
          ) {
            return;
          } else if (x.event === "vad.speech_start") {
            if (timer.current) clearTimeout(timer.current);
            bargeIn();
          } else if (x.event === "transcript.partial") {
            setCaption(pending.current + " " + x.text);
          } else if (x.event === "transcript.final") {
            pending.current = (pending.current + " " + x.text).trim();
            setCaption(pending.current);
            if (timer.current) clearTimeout(timer.current);
            timer.current = setTimeout(
              () => {
                const final = pending.current;
                pending.current = "";
                setCaption("");
                if (final) {
                  setState("thinking");
                  endOfTurn.current =
                    performance.now() - lastSpeech.current < 5000
                      ? lastSpeech.current
                      : 0;
                  lastSpeech.current = 0;
                  sentence.current(final, x.language);
                }
              },
              call ? 140 : 420,
            );
          } else if (x.id === generation.current) {
            if (x.event === "complete") {
              if (noAudio.current) clearTimeout(noAudio.current);
              complete.current = true;
              if (!players.current.size) setState("listening");
              return;
            }
            try {
              if (x.event === "silent") throw new Error("No speech");
              if (x.event !== "pcm" && x.event !== "audio") return;
              const bytes = Uint8Array.from(atob(x.audio), (c) =>
                c.charCodeAt(0),
              );
              if (x.event === "pcm") {
                const pcm = new DataView(bytes.buffer);
                const buffer = sound.createBuffer(1, bytes.length / 2, 24000);
                const channel = buffer.getChannelData(0);
                for (let i = 0; i < channel.length; i++)
                  channel[i] = pcm.getInt16(i * 2, true) / 32768;
                queueAudio(buffer, x.id, false);
              } else {
                queueAudio(
                  await sound.decodeAudioData(bytes.buffer),
                  x.id,
                  true,
                );
              }
            } catch {
              if (x.id !== generation.current) return;
              interrupt();
              setFailed(true);
              setState("listening");
            }
          }
        };
      }
      join.current = (course, revision) => {
        if (key !== connection.current || document.hidden) return;
        currentCourse = course;
        latest.current = revision;
        if (retry.current) clearTimeout(retry.current);
        if (timer.current) clearTimeout(timer.current);
        if (watchdog.current) clearTimeout(watchdog.current);
        pending.current = "";
        setCaption("");
        interrupt();
        const old = socket.current;
        socket.current = null;
        node.port.onmessage = null;
        old?.close();
        attempts = 0;
        setState("connecting");
        setConnected(false);
        void connect().catch(() => {
          if (key === connection.current) {
            stop();
            setFailed(true);
          }
        });
      };
      await connect();
    } catch {
      if (key === connection.current) {
        stop();
        setFailed(true);
      }
    }
  }
  function mute() {
    stream.current?.getAudioTracks().forEach((track) => {
      track.enabled = muted;
    });
    isMuted.current = !muted;
    if (!muted) {
      if (timer.current) clearTimeout(timer.current);
      pending.current = "";
      setCaption("");
    }
    setMuted(!muted);
  }
  return {
    state,
    connected,
    meter,
    join: (id: string, revision: number) => join.current?.(id, revision),
    caption,
    latency: timingSummary(latencies),
    interruption: timingSummary(interruptions),
    listen: () => setState("listening"),
    start,
    speak,
    stop,
    failed,
    muted,
    mute,
    interrupt,
    generation,
  };
}
