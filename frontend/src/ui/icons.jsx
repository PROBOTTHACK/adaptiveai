// The only place icons are drawn: 24px stroke glyphs that inherit currentColor. Decorative, so always aria-hidden.
const icon = (paths, { fill = false, stroke = 2.2 } = {}) =>
  function Icon({ className = "size-[18px]", ...props }) {
    return (
      <svg
        viewBox="0 0 24 24"
        fill={fill ? "currentColor" : "none"}
        stroke={fill ? "none" : "currentColor"}
        strokeWidth={stroke}
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
        focusable="false"
        className={className}
        {...props}
      >
        {paths}
      </svg>
    );
  };

// Status and actions
export const Check = icon(<path d="m5 12 5 5 9-10" />, { stroke: 2.8 });
export const X = icon(<path d="M6 6l12 12M18 6 6 18" />, { stroke: 2.8 });
export const Lock = icon(<path d="M6 11h12v10H6zM8 11V7a4 4 0 0 1 8 0v4" />);
export const Pause = icon(<path d="M9 5v14M15 5v14" />, { stroke: 2.6 });
export const Play = icon(<path d="M8 5v14l11-7z" />, { fill: true });
export const Skip = icon(<path d="m6 17 5-5-5-5M13 17l5-5-5-5" />);
export const ArrowRight = icon(<path d="M5 12h14M13 6l6 6-6 6" />, { stroke: 2.6 });
export const ArrowLeft = icon(<path d="M19 12H5M11 6l-6 6 6 6" />, { stroke: 2.6 });
export const ChevronDown = icon(<path d="m6 9 6 6 6-6" />);
export const Plus = icon(<path d="M12 5v14M5 12h14" />);
export const Minus = icon(<path d="M5 12h14" />);
export const Fit = icon(<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" />);
export const Copy = icon(<path d="M9 9h11v11H9zM5 15H4V4h11v1" />);
export const Download = icon(<path d="M12 3v12M7 10l5 5 5-5M5 21h14" />);
export const External = icon(<path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5" />);
export const Refresh = icon(<path d="M20 11a8 8 0 1 0-2.3 5.7M20 5v6h-6" />);
export const Flag = icon(<path d="M4 22V4h13l-2 4 2 4H4" />);
export const Alert = icon(<path d="M12 3l9.5 17h-19zM12 10v4M12 17.5v.01" />);
export const Info = icon(<path d="M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 11v5M12 8v.01" />);
export const LogOut = icon(<path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 16l-4-4 4-4M6 12h10" />);

// Navigation and places
export const Logo = icon(<path d="M6 21V11a5 5 0 0 1 5-5h7M15 3l3 3-3 3M6 14c0-3 2-4 5-4" />);
export const Dashboard = icon(<path d="M3 3h7v9H3zM14 3h7v5h-7zM14 12h7v9h-7zM3 16h7v5H3z" />);
export const Target = icon(<path d="M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM12 12h.01" />);
export const Clipboard = icon(<path d="M8 2h8v4H8zM16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2M9 14l2 2 4-4" />);
export const Book = icon(<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z" />);
export const Award = icon(<path d="M12 14a6 6 0 1 0 0-12 6 6 0 0 0 0 12zM15.5 13.5 17 22l-5-3-5 3 1.5-8.5" />);
export const Shield = icon(<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10zM9 12l2 2 4-4" />);
export const MapNodes = icon(
  <path d="M5 8.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5zM19 8.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5zM12 20.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5zM6.5 8 11 16M17.5 8 13 16" />
);
export const RouteList = icon(
  <path d="M6 7.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5zM6 21.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5zM6 7.5v9M11 5h9M11 19h9M11 12h6" />
);
export const Branch = icon(
  <path d="M6 8.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5zM6 20.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5zM18 14.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5zM6 8.5v7M8 7c5 0 7.5 2 8 3M8 17c5 0 7.5-2 8-3" />
);
export const Calendar = icon(<path d="M3 5h18v16H3zM16 3v4M8 3v4M3 10h18" />, { stroke: 2 });
export const Clock = icon(<path d="M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3 2" />, { stroke: 2 });
export const Wrench = icon(
  <path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z" />
);
export const FinishFlag = icon(<path d="M4 22V4M4 4h13l-2 4 2 4H4" />);
export const Video = icon(<path d="M8 5v14l11-7z" />, { fill: true });

// Concept glyphs (see ui/concepts.js)
export const Markup = icon(<path d="M16 18l6-6-6-6M8 6l-6 6 6 6" />);
export const Brush = icon(<path d="M12 20h9M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4z" />);
export const Braces = icon(
  <path d="M8 3H7a2 2 0 0 0-2 2v5a2 2 0 0 1-2 2 2 2 0 0 1 2 2v5a2 2 0 0 0 2 2h1M16 21h1a2 2 0 0 0 2-2v-5a2 2 0 0 1 2-2 2 2 0 0 1-2-2V5a2 2 0 0 0-2-2h-1" />
);
export const Parens = icon(<path d="M9 3C6 6 6 18 9 21M15 3c3 3 3 15 0 18M10 12h4" />);
export const Hourglass = icon(
  <path d="M5 22h14M5 2h14M17 22v-4.2a2 2 0 0 0-.6-1.4L12 12l-4.4 4.4A2 2 0 0 0 7 17.8V22M7 2v4.2a2 2 0 0 0 .6 1.4L12 12l4.4-4.4A2 2 0 0 0 17 6.2V2" />
);
export const Cloud = icon(<path d="M12 13v8M8 17l4 4 4-4M20.9 16.6A5 5 0 0 0 18 7h-1.3A8 8 0 1 0 4 15.3" />);
export const Toggle = icon(<path d="M7 7h10a5 5 0 0 1 0 10H7A5 5 0 0 1 7 7zM16 9a3 3 0 1 0 0 6 3 3 0 1 0 0-6z" />);
export const Cycle = icon(
  <path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8M21 3v5h-5M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16M8 16H3v5" />
);
export const Database = icon(
  <path d="M12 3c4.97 0 9 1.34 9 3s-4.03 3-9 3-9-1.34-9-3 4.03-3 9-3zM3 6v6c0 1.66 4.03 3 9 3s9-1.34 9-3V6M3 12v6c0 1.66 4.03 3 9 3s9-1.34 9-3v-6" />
);
