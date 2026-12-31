import { useLayoutEffect, useRef } from "react";
import { drawBoard, paperGrain } from "../drawing";

export function Sketchboard({ home, paused }: { home: boolean; paused: boolean }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useLayoutEffect(() => {
    document.body.classList.toggle("paused", paused);
  }, [paused]);
  useLayoutEffect(() => {
    document.body.classList.toggle("landing", home);
    if (!document.documentElement.style.getPropertyValue("--grain")) paperGrain();
    const redraw = () => {
      if (canvas.current) drawBoard(canvas.current, home);
    };
    redraw();
    window.addEventListener("resize", redraw);
    return () => window.removeEventListener("resize", redraw);
  }, [home]);
  return (
    <>
      <div id="backdrop" aria-hidden="true">
        <canvas id="drafting" ref={canvas} />
      </div>
      {home && (
        <div className="homeArt" aria-hidden="true">
          <div className="hang left">
            <div className="twine" />
            <div className="planet" />
          </div>
          <div className="hang right">
            <div className="twine" />
            <div className="moon" />
          </div>
        </div>
      )}
    </>
  );
}
