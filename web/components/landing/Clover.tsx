/** Sahay mark: four touching dots, one for each side of a family's care. */
export default function Clover({ size = 48, className }: { size?: number; className?: string }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 48 48"
      className={className}
      aria-hidden="true"
      focusable="false"
    >
      <circle cx="24" cy="11.6" r="8.9" fill="currentColor" />
      <circle cx="11.6" cy="24" r="8.9" fill="currentColor" />
      <circle cx="36.4" cy="24" r="8.9" fill="currentColor" />
      <circle cx="24" cy="36.4" r="8.9" fill="currentColor" />
    </svg>
  );
}

export function Arrow({ className }: { className?: string }) {
  return (
    <svg width="24" height="24" viewBox="0 0 24 24" className={className} aria-hidden="true" focusable="false">
      <path
        d="M3.5 12h16M14 6.5 19.5 12 14 17.5"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function Person({ className }: { className?: string }) {
  return (
    <svg width="20" height="20" viewBox="0 0 20 20" className={className} aria-hidden="true" focusable="false">
      <circle cx="10" cy="6.5" r="3.4" fill="none" stroke="currentColor" strokeWidth="1.5" />
      <path d="M3.8 17.2c.7-3.2 3.1-5 6.2-5s5.5 1.8 6.2 5" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}
