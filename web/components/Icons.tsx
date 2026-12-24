/** One drawn icon set: 20px grid, 1.6 stroke, round caps. No emoji, no unicode stand-ins. */
type P = { size?: number; className?: string; title?: string };

function Svg({ size = 18, className, title, children }: P & { children: React.ReactNode }) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth={1.6}
      strokeLinecap="round" strokeLinejoin="round" className={className} aria-hidden={title ? undefined : true} role={title ? "img" : undefined}>
      {title && <title>{title}</title>}
      {children}
    </svg>
  );
}

/** Brand mark: a rounded square with a pulse line. */
export const Logo = ({ size = 22, className, title }: P) => (
  <svg width={size} height={size} viewBox="0 0 24 24" className={className} aria-hidden={title ? undefined : true} role={title ? "img" : undefined}>
    {title && <title>{title}</title>}
    <rect width="24" height="24" rx="6" fill="currentColor" />
    <path d="M4.5 12.5h3.6l2-4.8 3.4 9 2.2-4.2h3.8" fill="none" stroke="var(--logo-fg, #fff)" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
);
export const ChatIcon = (p: P) => <Svg {...p}><path d="M3.5 4.5h13v9h-7l-4 3v-3h-2z" /></Svg>;
export const Heart = (p: P) => <Svg {...p}><path d="M10 16.5S3.5 12.6 3.5 8A3.3 3.3 0 0 1 10 6.8 3.3 3.3 0 0 1 16.5 8c0 4.6-6.5 8.5-6.5 8.5z" /></Svg>;
export const Activity = (p: P) => <Svg {...p}><path d="M2.5 10h3.5l2-5.5 4 11 2-5.5h3.5" /></Svg>;
export const Gauge = (p: P) => <Svg {...p}><path d="M3 14a7 7 0 1 1 14 0" /><path d="m10 14 3.5-4.500" /></Svg>;
export const Book = (p: P) => <Svg {...p}><path d="M4 3.5h9a2 2 0 0 1 2 2v11H6a2 2 0 0 1-2-2z" /><path d="M4 14.5a2 2 0 0 1 2-2h9" /></Svg>;
export const Plus = (p: P) => <Svg {...p}><path d="M10 4v12M4 10h12" /></Svg>;
export const Chevron = (p: P) => <Svg {...p}><path d="m6 8 4 4 4-4" /></Svg>;
export const Mic = (p: P) => <Svg {...p}><rect x="7.5" y="2.5" width="5" height="9" rx="2.5" /><path d="M4.5 9.5a5.5 5.5 0 0 0 11 0" /><path d="M10 15v2.5" /></Svg>;
export const Stop = (p: P) => <Svg {...p}><rect x="5" y="5" width="10" height="10" rx="1.5" /></Svg>;
export const Send = (p: P) => <Svg {...p}><path d="M3.5 10h12" /><path d="M11 5.5 15.5 10 11 14.5" /></Svg>;
export const Check = (p: P) => <Svg {...p}><path d="m4 10.5 4 4 8-9" /></Svg>;
export const Cross = (p: P) => <Svg {...p}><path d="m5 5 10 10M15 5 5 15" /></Svg>;
export const Alert = (p: P) => <Svg {...p}><path d="M10 2.8 18 17H2z" /><path d="M10 8v4" /><path d="M10 14.6v.1" /></Svg>;
export const Download = (p: P) => <Svg {...p}><path d="M10 3v10" /><path d="m5.5 8.5 4.5 4.5 4.5-4.5" /><path d="M3.5 16.5h13" /></Svg>;
export const Erase = (p: P) => <Svg {...p}><path d="M3.5 5.5h13" /><path d="M8 5.5V3.5h4v2" /><path d="M5 5.5 6 17h8l1-11.5" /></Svg>;
export const Refresh = (p: P) => <Svg {...p}><path d="M16 10a6 6 0 1 1-1.8-4.3" /><path d="M16 3.5v3.5h-3.5" /></Svg>;
export const ThumbUp = (p: P) => <Svg {...p}><path d="M6.5 9 9.5 3c1.2 0 2 .9 2 2v3h4a1.5 1.5 0 0 1 1.5 1.8l-1.2 6A1.5 1.5 0 0 1 14.3 17H6.5z" /><path d="M3 9h3.5v8H3z" /></Svg>;
export const ThumbDown = (p: P) => <Svg {...p}><path d="M13.5 11 10.5 17c-1.2 0-2-.9-2-2v-3h-4A1.5 1.5 0 0 1 3 10.2l1.2-6A1.5 1.5 0 0 1 5.7 3h7.8z" /><path d="M17 11h-3.5V3H17z" /></Svg>;
export const Sheet = (p: P) => <Svg {...p}><path d="M5 2.5h7l3 3v12H5z" /><path d="M12 2.5v3h3" /><path d="M7.5 9.5h5M7.5 12.5h5" /></Svg>;
export const Phone = (p: P) => <Svg {...p}><rect x="5.5" y="2" width="9" height="16" rx="2" /><path d="M9 15h2" /></Svg>;
export const Panel = (p: P) => <Svg {...p}><rect x="3" y="3.5" width="14" height="13" rx="1.5" /><path d="M12 3.5v13" /></Svg>;

/** Chat assistant mark: a green rounded tile holding a ring. */
export const CareMark = ({ size = 22, className, title }: P) => (
  <svg width={size} height={size} viewBox="0 0 24 24" className={className} aria-hidden={title ? undefined : true} role={title ? "img" : undefined}>
    {title && <title>{title}</title>}
    <rect width="24" height="24" rx="7" fill="var(--mark, #5be24f)" />
    <circle cx="12" cy="12" r="7.2" fill="var(--mark-ink, #0c3b09)" />
    <circle cx="12" cy="12" r="4.6" fill="var(--mark, #5be24f)" />
  </svg>
);
export const Menu = (p: P) => <Svg {...p}><path d="M3.5 6h13M3.5 10h13M3.5 14h8" /></Svg>;
export const More = (p: P) => (
  <Svg {...p}><circle cx="5" cy="10" r=".9" fill="currentColor" /><circle cx="10" cy="10" r=".9" fill="currentColor" /><circle cx="15" cy="10" r=".9" fill="currentColor" /></Svg>
);
export const Plane = (p: P) => <Svg {...p}><path d="M16.8 3.2 3.4 9.1l5.9 1.6 1.6 5.9z" fill="currentColor" strokeWidth={1.4} /></Svg>;

/** Two-tone pictograms for the starter cards. Tinted by the tile's --pic colour. */
function Pic({ size = 22, children }: { size?: number; children: React.ReactNode }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.5} strokeLinecap="round" strokeLinejoin="round" aria-hidden>{children}</svg>;
}
export const PicParcel = ({ size }: P) => (
  <Pic size={size}><path d="M4 8.2 12 4l8 4.2v7.6L12 20l-8-4.2z" fill="currentColor" fillOpacity=".16" /><path d="M4 8.2 12 12.4l8-4.2M12 12.4V20" /><path d="m8 6.1 8 4.2" /></Pic>
);
export const PicCapsule = ({ size }: P) => (
  <Pic size={size}><g transform="rotate(-45 12 12)"><rect x="3.5" y="8.5" width="17" height="7" rx="3.5" /><path d="M12 8.5h4.5a3.5 3.5 0 0 1 0 7H12z" fill="currentColor" fillOpacity=".28" /><path d="M12 8.5v7" /></g></Pic>
);
export const PicCalendar = ({ size }: P) => (
  <Pic size={size}><rect x="4" y="5.5" width="16" height="14" rx="3" fill="currentColor" fillOpacity=".14" /><path d="M4 10h16M8.5 3.5v3.5M15.5 3.5v3.5" /><path d="m9.5 14.6 1.8 1.7 3.4-3.5" /></Pic>
);
export const PicShield = ({ size }: P) => (
  <Pic size={size}><path d="M12 3.5 19 6v5.4c0 4.2-2.9 7.5-7 9.1-4.1-1.6-7-4.9-7-9.1V6z" fill="currentColor" fillOpacity=".16" /><path d="M12 8.5v4.2M12 15.6v.1" /></Pic>
);
export const Arrow = (p: P) => <Svg {...p}><path d="M4 10h12" /><path d="M11 5l5 5-5 5" /></Svg>;
export const Search = (p: P) => <Svg {...p}><circle cx="9" cy="9" r="5" /><path d="m13 13 3.500 3.500" /></Svg>;
export const Copy = (p: P) => <Svg {...p}><rect x="7" y="7" width="9.500" height="9.500" rx="2" /><path d="M13 4.500A1.500 1.500 0 0 0 11.500 3.500H5a1.500 1.500 0 0 0-1.500 1.500v6.500A1.500 1.500 0 0 0 4.500 13" /></Svg>;
export const Volume = (p: P) => <Svg {...p}><path d="M3.500 8v4h2.700L10 15.500v-11L6.200 8z" /><path d="M12.800 7.500a3.500 3.500 0 0 1 0 5M15 5.500a6.500 6.500 0 0 1 0 9" /></Svg>;
export const Globe = (p: P) => <Svg {...p}><circle cx="10" cy="10" r="6.500" /><path d="M3.500 10h13M10 3.500c2 2 2.800 4.200 2.800 6.500S12 14.500 10 16.500C8 14.500 7.200 12.300 7.200 10S8 5.500 10 3.500z" /></Svg>;
export const Person = (p: P) => <Svg {...p}><circle cx="10" cy="6.500" r="3.300" /><path d="M4 17c.6-3.200 3-5 6-5s5.400 1.800 6 5" /></Svg>;

/** Sahay mark: four touching dots, one for each side of a family's care. */
export default function Clover({ size = 48, className }: P) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" fill="currentColor" className={className} aria-hidden focusable="false">
      <circle cx="24" cy="11.6" r="8.9" /><circle cx="11.6" cy="24" r="8.9" /><circle cx="36.4" cy="24" r="8.9" /><circle cx="24" cy="36.4" r="8.9" />
    </svg>
  );
}
