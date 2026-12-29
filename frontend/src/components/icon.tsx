/** Line drawings on a 24 × 24 grid. Always next to a text, so they are hidden from screen readers. */
const PATHS = {
  overview: "M4 11 12 4l8 7v9h-5v-6H9v6H4z",
  surveys: "M8 5H5v16h14V5h-3M8 3h8v4H8zM8.5 12h7M8.5 16h5",
  results: "M4 20h16M7 20v-7M12 20V5M17 20v-10",
  users:
    "M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7M2.5 20c0-4 3-6 6.5-6s6.5 2 6.5 6M16 4.5a3.5 3.5 0 0 1 0 6M18 14.5c2.2.800 3.5 2.7 3.5 5.5",
  schools: "M3 9l9-5 9 5-9 5zM7 11.5V17c3 2.5 7 2.5 10 0v-5.5M21 9v6",
  map: "M12 21.5C7 15.5 5 12.5 5 9.5a7 7 0 0 1 14 0c0 3-2 6-7 12M12 12a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5",
  audit: "M12 7v5l3.5 2M12 21a9 9 0 1 0-9-9M3 7v5h5",
  settings:
    "M4 7h9M17 7h3M4 17h3M11 17h9M15 9.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5M9 19.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5",
  notifications: "M6 16V11a6 6 0 0 1 12 0v5l2 2H4zM10 21h4",
  account: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8M4 21c0-4.5 3.5-7 8-7s8 2.5 8 7",
  answered: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18M8 12.5l3 3 5.5-6.5",
  waiting: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18M12 7v5l3.5 2",
  invited: "M3 6h18v13H3zM3 7l9 7 9-7",
  menu: "M4 7h16M4 12h16M4 17h16",
  close: "M6 6l12 12M18 6 6 18",
} as const;

export type IconName = keyof typeof PATHS;

export function Icon({ name }: { name: IconName }) {
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
      <path d={PATHS[name]} />
    </svg>
  );
}
