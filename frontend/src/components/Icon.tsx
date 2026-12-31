const paths = {
  bookmark: <path d="M5 3h14v18l-7-5-7 5Z" />,
  thumb: <path d="M7 10H3v11h4zM7 11c3-2 4-6 5-9 4 0 3 5 2 7h5c2 0 3 1 2 4l-2 7q-1 1-3 1H7" />,
  add: <path d="M12 3v18M3 12h18" />,
  check: <path d="m3 12 6 6L21 5" />,

  lock: (
    <>
      <rect x="4" y="10" width="16" height="12" rx="2" />
      <path d="M7 10V7a5 5 0 1 1 10 0v3M12 15v3" />
    </>
  ),
  search: (
    <>
      <circle cx="10.5" cy="10.5" r="7.5" />
      <path d="m16 16 5 5" />
    </>
  ),
  list: <path d="M8 6h13M8 12h13M8 18h13M3 6h.6M3 12h.6M3 18h.6" strokeWidth="2.2" />,
  map: (
    <>
      <circle cx="12" cy="12" r="3" />
      <ellipse cx="12" cy="12" rx="11.5" ry="5.5" transform="rotate(-36 12 12)" />
      <circle cx="5" cy="5" r="1" />
      <path d="M18 18v4m-2-2h4" />
    </>
  ),
  arrow: <path d="M4 12h16m-6-6 6 6-6 6" />,
  close: <path d="m6 6 12 12M6 18 18 6" />,
  people: (
    <>
      <circle cx="9" cy="7" r="3.5" />
      <path d="M2 20v-2a5 5 0 0 1 5-5h4a5 5 0 0 1 5 5v2M16 4a3.5 3.5 0 0 1 0 6.5m2 3q4 1 4 6" />
    </>
  ),
  globe: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M3 12h18M12 3q-8 9 0 18 8-9 0-18" />
    </>
  ),
  menu: <path d="M3 6q8-1 18 0M3 12l17-.4M3 18q8-.4 17 0" strokeWidth="2.4" />,
  pause: (
    <>
      <circle cx="12" cy="12" r="10" />
      <path d="M9 8v8M15 8v8" strokeWidth="3" />
    </>
  ),
  play: (
    <>
      <circle cx="12" cy="12" r="10" />
      <path d="m10 8 6 4-6 4Z" fill="currentColor" />
    </>
  ),
  link: <path d="M10 14l4-4M8 11l-3 3a4 4 0 0 0 6 6l3-3M16 13l3-3a4 4 0 0 0-6-6l-3 3" />,
  star: <path fill="currentColor" d="M12 1Q13 11 23 12 13 13 12 23 11 13 1 12 11 11 12 1Z" />,
};
export function Icon({ name, size = 19 }: { name: keyof typeof paths; size?: number }) {
  return (
    <svg
      className="ic"
      aria-hidden="true"
      viewBox="0 0 24 24"
      width={size}
      height={size}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
    >
      {paths[name]}
    </svg>
  );
}
