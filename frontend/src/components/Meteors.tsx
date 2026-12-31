import { useEffect, useRef, useState, type CSSProperties } from "react";
import type { Label } from "../api";
import { Icon } from "./Icon";

type Flight = { x: number; direction: number; name: string; scale: number; height: number };
function lanes(width: number, height: number): Flight[] {
  const compact = width < 670 || height < 545;
  return [
    {
      x: 0.62,
      direction: -1,
      name: "mint",
      scale: compact ? 1 : 0.88,
      height: compact ? 0.26 : 0.173,
    },
    {
      x: compact ? 0.29 : 0.15,
      direction: 1,
      name: "red",
      scale: 1,
      height: compact ? 0.748 : 0.794,
    },
    ...(compact ? [] : [{ x: 0.713, direction: 1, name: "star", scale: 0.83, height: 0.785 }]),
  ];
}
type Props = { method: string; labels: Label[]; paused: boolean; open: (id: string) => void };
export function Meteors({ method, labels, paused, open }: Props) {
  const [size, setSize] = useState({ w: window.innerWidth, h: window.innerHeight });
  const [offsets, setOffsets] = useState([0, 1, 2]);
  const [frozen, setFrozen] = useState(false);
  const [focus, setFocus] = useState(false);
  const stopped = paused || frozen || focus;
  const motion = useRef<HTMLDivElement>(null);
  const { w, h } = size;
  const paths = lanes(w, h).slice(0, labels.length);
  const diameter = (f: Flight) =>
    f.scale *
    (h < 545
      ? Math.max(65, Math.min(96, h * 0.194))
      : w < 670
        ? Math.min(118, w * 0.263)
        : Math.max(108, Math.min(w * 0.118, h * 0.186, 185)));
  const positions = useRef<number[]>([]);
  useEffect(() => {
    function resize() {
      positions.current = [];
      setSize({ w: innerWidth, h: innerHeight });
      setFrozen(false);
    }
    window.addEventListener("resize", resize);
    return () => window.removeEventListener("resize", resize);
  }, []);
  useEffect(() => {
    const mast = document.getElementById("mast")!;
    const bounds = mast.getBoundingClientRect();
    const edge = mast.querySelector(".searchSlot")!.getBoundingClientRect();
    const title = mast.querySelector("#wordmark")!.getBoundingClientRect();
    const items = Array.from(motion.current!.querySelectorAll("button")).map((button, i) => ({
      button,
      path: paths[i],
      radius: diameter(paths[i]),
      height: button.offsetHeight,
    }));
    let last = 0,
      handle = 0;
    // Update positions directly. React only rerenders labels as they wrap.
    function frame(now: number) {
      const dt = !last || stopped ? 0 : Math.min(0.06, (now - last) / 1000);
      last = now;
      items.forEach(({ button, path, radius, height }, index) => {
        const dir = path.direction;
        let x =
          (positions.current[index] ?? path.x * w) +
          dir * Math.max(23, w * 0.035) * (index === 0 ? 0.87 : 1) * dt;
        if (dir > 0 ? x > w + radius : x < -radius) {
          x = dir > 0 ? -radius : w + radius;
          setOffsets((prev) => {
            const next = [...prev];
            const occupied = prev.slice(0, items.length).filter((_, i) => i !== index);
            do {
              next[index] = (next[index] + 1) % labels.length;
            } while (occupied.includes(next[index]));
            return next;
          });
        }
        positions.current[index] = x;
        const short = h < 545,
          small = w < 670;
        const phase = (x / w) * Math.PI * 2.1 + (index ? 1.2 : -0.4);
        const base = short ? (index === 0 ? 0.16 : 0.83) : path.height;
        let y =
          h * (base + Math.sin(phase) * (short ? 0.013 : small ? 0.023 : index ? 0.034 : 0.029));
        if (index === 0 && !short) {
          const t = Math.min(
            1,
            Math.max(0, (Math.min(x, w - x) - title.left + radius * 1.06) / (radius + 1)),
          );
          y =
            Math.min(y, Math.max(height * 0.7, bounds.top - height * 0.5 - 6)) +
            h * (small ? 0.024 : 0.169) * (1 - t);
        }
        if (index > 0) y = Math.max(y, edge.bottom + height * 0.5 + (short ? 3 : 11));
        const tilt = dir * (Math.cos(phase) * 7 - 1);
        button.style.transform =
          "translate3d(" + x + "px," + y + "px,0) translate(-50%,-50%) rotate(" + tilt + "deg)";
        button.tabIndex = x > radius * 0.22 && x < w - radius * 0.22 ? 0 : -1;
      });
      if (!stopped) handle = requestAnimationFrame(frame);
    }
    frame(0);
    return () => cancelAnimationFrame(handle);
  }, [w, h, stopped, labels.length, method]);
  return (
    <div ref={motion} id="fliers" role="group" aria-label="Flying phrases">
      {paths.map((path, index) => {
        const label = labels[offsets[index] % labels.length];
        return (
          <button
            key={path.name}
            className="meteor"
            aria-label={"Open phrase: " + label.display_text}
            onPointerEnter={() => setFrozen(true)}
            onPointerLeave={() => setFrozen(false)}
            onPointerCancel={() => setFrozen(false)}
            onFocus={() => setFocus(true)}
            onBlur={() => setFocus(false)}
            onClick={() => open(label.definition_id)}
            style={
              {
                "--size": diameter(path) + "px",
                "--face": path.direction,
                "--img": "var(--" + path.name + ")",
              } as CSSProperties
            }
          >
            <span className="body">
              <span className="stone" />
              <span className="slip">{label.display_text}</span>
              <span className="catch">
                Open <Icon name="arrow" size={14} />
              </span>
            </span>
          </button>
        );
      })}
    </div>
  );
}
