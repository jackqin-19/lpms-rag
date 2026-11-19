import React from "react";
export default function Icon({ name, size = 20, ...props }) {
  const paths = {
    chat: (
      <>
        <path d="M4 4h16v12H9l-5 4Z" />
        <path d="M8 8h8M8 12h5" />
      </>
    ),
    stop: <rect x="6" y="6" width="12" height="12" rx="1" />,
    copy: (
      <>
        <rect x="8" y="8" width="12" height="13" rx="2" />
        <path d="M16 8V3H3v13h5" />
      </>
    ),
    download: (
      <>
        <path d="M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5" />
      </>
    ),
    more: (
      <>
        <circle cx="5" cy="12" r="1" />
        <circle cx="12" cy="12" r="1" />
        <circle cx="19" cy="12" r="1" />
      </>
    ),
    archive: (
      <>
        <path d="M4 8h16v13H4ZM3 3h18v5H3ZM9 12h6" />
      </>
    ),
    home: (
      <>
        <path d="m3 10 9-7 9 7v10H3Z" />
        <path d="M9 20v-7h6v7" />
      </>
    ),
    search: (
      <>
        <circle cx="10.5" cy="10.5" r="6.5" />
        <path d="m16 16 5 5" />
      </>
    ),
    book: (
      <>
        <path d="M4 4h6a3 3 0 0 1 3 3v14a4 4 0 0 0-4-2H4ZM20 4h-4a3 3 0 0 0-3 3v14a4 4 0 0 1 4-2h3Z" />
      </>
    ),
    tasks: (
      <>
        <rect x="5" y="4" width="15" height="17" rx="2" />
        <path d="M9 2h7v4H9ZM9 11h7M9 16h7" />
      </>
    ),
    settings: (
      <>
        <circle cx="12" cy="12" r="3" />
        <path d="m9 3 1-1h4l1 3 3 1 3 3-1 3 1 3-3 3-3 1-1 3h-4l-1-3-3-1-3-3 1-3-1-3 3-3 3-1Z" />
      </>
    ),
    arrow: <path d="M4 12h15m-5-5 5 5-5 5" />,
    plus: <path d="M12 4v16M4 12h16" />,
    upload: (
      <>
        <path d="M12 16V3m-5 5 5-5 5 5M4 15v6h16v-6" />
      </>
    ),
    file: (
      <>
        <path d="M5 2h10l5 5v15H5ZM15 2v6h5M8 12h9M8 16h7" />
      </>
    ),
    pulse: (
      <>
        <path d="M2 12h4l3-7 5 14 3-7h5" />
        <path d="M3 3h18M3 21h18" opacity=".35" />
      </>
    ),
    rotate: (
      <>
        <circle cx="12" cy="12" r="3" />
        <path d="M12 9C5 7 7 1 12 3s4 4 0 6Zm3 4c5-4 9 1 5 5s-6 1-5-5Zm-5 2c2 6-5 8-7 3s2-6 7-3Z" />
      </>
    ),
    valve: (
      <>
        <path d="m3 8 9 5-9 5Zm18 0-9 5 9 5ZM12 13V4M7 4h10M12 1v3" />
      </>
    ),
    grid: (
      <>
        <rect x="3" y="3" width="7" height="7" rx="1" />
        <rect x="14" y="3" width="7" height="7" rx="1" />
        <rect x="3" y="14" width="7" height="7" rx="1" />
        <rect x="14" y="14" width="7" height="7" rx="1" />
      </>
    ),
    check: <path d="m4 12 5 5L20 6" />,
    link: (
      <>
        <path
          d="m9 15 6-6M8 16l-2 2a4 4 0 0 1-6-6l5-5a4 4 0 0 1 6 0M16 8l2-2a4 4 0 0 1 6 6l-5 5a4 4 0 0 1-6 0"
          transform="translate(1 0) scale(.9)"
        />
      </>
    ),
    close: <path d="m5 5 14 14M19 5 5 19" />,
    clock: (
      <>
        <circle cx="12" cy="12" r="9" />
        <path d="M12 7v6l4 2" />
      </>
    ),
    chevron: <path d="m9 5 7 7-7 7" />,
    refresh: (
      <>
        <path d="M20 7a9 9 0 1 0 1 9M20 2v6h-6" />
      </>
    ),
    shield: (
      <>
        <path d="m12 2 9 4v6c0 5-9 10-9 10S3 17 3 12V6Z" />
        <path d="m8 12 3 3 5-6" />
      </>
    ),
  };
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.65"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      {...props}
    >
      {paths[name] || paths.file}
    </svg>
  );
}
