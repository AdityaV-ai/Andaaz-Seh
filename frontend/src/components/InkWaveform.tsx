import { useEffect, useRef } from "react";

interface Props {
  analyser: AnalyserNode | null;
  height?: number;
  className?: string;
}

/** The live microphone signal drawn as a wavering ink line. */
export function InkWaveform({ analyser, height = 96, className }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const el = canvas.current;
    if (!el) return;
    const ctx = el.getContext("2d");
    if (!ctx) return;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const ink = getComputedStyle(el).getPropertyValue("--ink-700").trim() || "#4a3423";
    const data = new Uint8Array(analyser?.fftSize ?? 1024);
    let raf = 0;
    let level = 0;

    const draw = () => {
      const dpr = window.devicePixelRatio || 1;
      const w = el.clientWidth;
      const h = el.clientHeight;
      if (el.width !== w * dpr || el.height !== h * dpr) {
        el.width = w * dpr;
        el.height = h * dpr;
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);

      if (analyser) analyser.getByteTimeDomainData(data);
      let peak = 0;
      for (let i = 0; i < data.length; i += 8) peak = Math.max(peak, Math.abs((data[i] ?? 128) - 128) / 128);
      level = level * 0.8 + peak * 0.2;

      // Three passes with slight offsets give the line a hand-inked, uneven edge.
      for (let pass = 0; pass < 3; pass++) {
        ctx.beginPath();
        const points = 120;
        for (let i = 0; i <= points; i++) {
          const x = (i / points) * w;
          const sample = analyser ? ((data[Math.floor((i / points) * (data.length - 1))] ?? 128) - 128) / 128 : 0;
          const envelope = Math.sin((i / points) * Math.PI);
          const y = h / 2 + sample * envelope * (h * 0.42) + (pass - 1) * 0.6;
          if (i === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.strokeStyle = ink;
        ctx.globalAlpha = pass === 1 ? 0.9 : 0.25;
        ctx.lineWidth = pass === 1 ? 2.2 : 1.2;
        ctx.lineCap = "round";
        ctx.lineJoin = "round";
        ctx.stroke();
      }
      ctx.globalAlpha = 1;
      if (analyser && !reduce) raf = requestAnimationFrame(draw);
    };

    draw();
    return () => cancelAnimationFrame(raf);
  }, [analyser]);

  return <canvas ref={canvas} className={className} style={{ width: "100%", height }} aria-hidden />;
}
