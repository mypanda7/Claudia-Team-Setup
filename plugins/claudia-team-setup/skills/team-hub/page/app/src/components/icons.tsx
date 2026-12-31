type P = { size?: number };
const base = (size = 22) => ({
  width: size,
  height: size,
  viewBox: '0 0 24 24',
  fill: 'none',
  stroke: 'currentColor',
  strokeWidth: 2,
  strokeLinecap: 'round' as const,
  strokeLinejoin: 'round' as const,
  'aria-hidden': true,
  focusable: false as const,
});

export const IncognitoIcon = ({ size = 26 }: P) => (
  <svg className="pc-spy" width={size} height={size} viewBox="0 0 48 48" aria-hidden="true" focusable={false}>
    <circle cx="24" cy="24" r="24" fill="var(--accent)" />
    <g fill="var(--accent-fg)">
      <path d="M16.8 14 19 6.8c.4-1.3 1.6-1.9 2.8-1.4L24 6.2l2.2-.8c1.2-.5 2.4.1 2.8 1.4L31.2 14c-4.8.8-9.6.8-14.4 0z" />
      <path d="M11 17.2c1.3-1 3-1.6 5.2-2 5 .9 10.6.9 15.6 0 2.2.4 3.9 1 5.2 2-3 2-7.7 2.8-13 2.8s-10-.8-13-2.8z" />
      <path d="M17.5 21.2c4 .9 9 .9 13 0V25c-.5 4.5-3 7-6.5 7s-6-2.5-6.5-7z" />
      <path d="M17 28.5 8.5 33.5c-1 2-1.5 4-1.7 6C10.5 43.8 16.5 46 24 46s13.5-2.2 17.2-6.5c-.2-2-.7-4-1.7-6L31 28.5 24 37z" />
    </g>
    <g fill="var(--accent)">
      <path d="M18.2 21.8h5c.2 2.4-.8 3.8-2.4 3.8s-2.7-1.4-2.6-3.8zM24.8 21.8h5c.1 2.4-1 3.8-2.6 3.8s-2.6-1.4-2.4-3.8zM23 21.8h2v1h-2z" />
      <path d="M17.6 11.4c4.2.8 8.6.8 12.8 0l.6 2.1c-4.6.8-9.4.8-14 0z" />
    </g>
    <path d="M17 29l2 6.500-2 1 7 8.5M31 29l-2 6.5 2 1-7 8.5M10 36l4-1.5M38 36l-4-1.5" fill="none" stroke="var(--accent)" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
);
export const BackIcon = ({ size }: P) => (
  <svg {...base(size)}><path d="M15 5l-7 7 7 7" /></svg>
);
export const PlusIcon = ({ size }: P) => (
  <svg {...base(size)}><path d="M12 5v14M5 12h14" /></svg>
);
export const PhotoIcon = ({ size }: P) => (
  <svg {...base(size)}><rect x="3" y="5" width="18" height="14" rx="2.5" /><circle cx="9" cy="10.5" r="1.6" /><path d="M4 17l5-4.5 4 3.5 3-2.5 4 3.5" /></svg>
);
export const UploadIcon = ({ size }: P) => (
  <svg {...base(size)}><path d="M12 16V4M7 9l5-5 5 5M4 20h16" /></svg>
);
export const FileTextIcon = ({ size }: P) => (
  <svg {...base(size)}><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z" /><path d="M14 2v6h6M16 13H8M16 17H8M10 9H8" /></svg>
);
export const SmileIcon = ({ size }: P) => (
  <svg {...base(size)}><circle cx="12" cy="12" r="9" /><path d="M8.5 14c.9 1.4 2.1 2 3.5 2s2.6-.6 3.5-2" /><path d="M9 9.5v.5M15 9.5v.5" /></svg>
);
export const GifIcon = ({ size }: P) => (
  <svg {...base(size)}><circle cx="12" cy="12" r="9.5" /><text x="12" y="15.2" textAnchor="middle" fontSize="8.5" fontWeight="700" fill="currentColor" stroke="none" fontFamily="Inter, sans-serif">GIF</text></svg>
);
export const CloseIcon = ({ size }: P) => (
  <svg {...base(size)}><path d="M6 6l12 12M18 6L6 18" /></svg>
);
export const DownloadIcon = ({ size }: P) => (
  <svg {...base(size)}><path d="M12 4v11M7 11l5 5 5-5M5 20h14" /></svg>
);
export const SendIcon = ({ size }: P) => (
  <svg {...base(size)}><path d="M4 12l16-8-6 16-2.5-6.5z" /></svg>
);
export const MoreIcon = ({ size }: P) => (
  <svg {...base(size)}><circle cx="5" cy="12" r="1.2" /><circle cx="12" cy="12" r="1.2" /><circle cx="19" cy="12" r="1.2" /></svg>
);
export const GearIcon = ({ size }: P) => (
  <svg {...base(size)}><circle cx="12" cy="12" r="3" /><path d="M10.3 2h3.4l.5 2.4 1.6.7 2.1-1.4 2.4 2.4-1.4 2.1.7 1.6 2.4.5v3.4l-2.4.5-.7 1.6 1.4 2.1-2.4 2.4-2.1-1.4-1.6.7-.5 2.4h-3.4l-.5-2.4-1.6-.7-2.1 1.4-2.4-2.4 1.4-2.1-.7-1.6-2.4-.5v-3.4l2.4-.5.7-1.6-1.4-2.1 2.4-2.4 2.1 1.4 1.6-.7z" /></svg>
);
export const MembersIcon = ({ size }: P) => (
  <svg {...base(size)}><circle cx="9" cy="8" r="3.2" /><path d="M3 20c0-3.3 2.7-5.5 6-5.5s6 2.2 6 5.5" /><path d="M16 5.5a3 3 0 010 5.6M21 19.5c0-2.4-1.4-4.2-3.5-5" /></svg>
);
export const EyeIcon = ({ size }: P) => (
  <svg {...base(size)}><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z" /><circle cx="12" cy="12" r="3" /></svg>
);
export const EyeOffIcon = ({ size }: P) => (
  <svg {...base(size)}><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z" /><circle cx="12" cy="12" r="3" /><path d="M4 4l16 16" /></svg>
);
export const FileIcon = ({ size }: P) => (
  <svg {...base(size)}><path d="M6 3h8l4 4v14H6zM14 3v4h4" /></svg>
);
export const SearchIcon = ({ size }: P) => (
  <svg {...base(size)}><circle cx="11" cy="11" r="6.5" /><path d="M16 16l4.5 4.5" /></svg>
);
export const ExpandIcon = ({ size, stroke }: P & { stroke?: number }) => (
  <svg {...base(size)} {...(stroke ? { strokeWidth: stroke } : {})}><path d="M9 5l7 7-7 7" /></svg>
);
export const InfoIcon = ({ size }: P) => (
  <svg {...base(size)}><circle cx="12" cy="12" r="9" /><path d="M12 11v6M12 7.5v.01" /></svg>
);

const person = <><circle cx="9" cy="8" r="3.2" /><path d="M3 20c0-3.3 2.7-5.5 6-5.5s6 2.2 6 5.5" /></>;
const bell = <path d="M6 16v-5a6 6 0 0112 0v5l2 2H4zM10 21h4" />;
const MENU_ICONS = {
  star: <path d="M12 3.5l2.6 5.3 5.9.9-4.2 4.1 1 5.8-5.3-2.8-5.3 2.8 1-5.8-4.2-4.1 5.9-.9z" />,
  family: <><circle cx="9" cy="8" r="3.2" /><path d="M3 20c0-3.3 2.7-5.5 6-5.5s6 2.2 6 5.5M16 5a3.2 3.2 0 010 6M17.5 14.8c2.1.7 3.5 2.5 3.5 5.2" /></>,
  link: <path d="M10 13a5 5 0 007.5.5l3-3a5 5 0 00-7-7l-1.7 1.7M14 11a5 5 0 00-7.5-.5l-3 3a5 5 0 007 7l1.7-1.7" />,
  rules: <path d="M8 6h13M8 12h13M8 18h13M3.5 6h.01M3.5 12h.01M3.5 18h.01" />,
  invite: <>{person}<path d="M19 8v6M16 11h6" /></>,
  edit: <path d="M4 20l1-4L16 5l3 3L8 19zM14 7l3 3" />,
  leave: <path d="M10 4H5v16h5M16 8l4 4-4 4M20 12H9" />,
  report: <path d="M5 21V4h12l-2 4.5 2 4.5H5" />,
  photo: <><rect x="3" y="5" width="18" height="14" rx="2.5" /><circle cx="9" cy="10.5" r="1.6" /><path d="M4 17l5-4.5 4 3.5 3-2.5 4 3.5" /></>,
  trash: <path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13" />,
  block: <><circle cx="12" cy="12" r="9" /><path d="M5.6 5.6l12.8 12.8" /></>,
  unblock: <><circle cx="12" cy="12" r="9" /><path d="M8 12l3 3 5-6" /></>,
  mute: <>{bell}<path d="M4 4l16 16" /></>,
  unmute: bell,
  vote: <><rect x="4" y="4" width="16" height="16" rx="3" /><path d="M8 12l3 3 5-6" /></>,
  reply: <path d="M9 7l-5 5 5 5M4 12h9a7 7 0 017 7" />,
  copy: <><rect x="9" y="9" width="11" height="11" rx="2" /><path d="M5 15H4V4h11v1" /></>,
  admin: <path d="M12 3l8 3v6c0 4.5-3.4 7.7-8 9-4.6-1.3-8-4.5-8-9V6z" />,
  shout: <path d="M4 5h16v11h-9l-5 4v-4H4z" />,
  profile: <><circle cx="12" cy="8" r="4" /><path d="M4 21c0-4 3.6-6 8-6s8 2 8 6" /></>,
  sun: <><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5L19 19M19 5l-1.5 1.5M6.5 17.5L5 19" /></>,
  moon: <path d="M20 14.5A8.5 8.5 0 019.5 4 8.5 8.5 0 1020 14.5z" />,
  sound: <path d="M4 9v6h4l5 4V5L8 9zM16 9a4 4 0 010 6M19 6.5a8 8 0 010 11" />,
  support: <><path d="M4 14v-2a8 8 0 0116 0v2M20 17v.5a3 3 0 01-3 3h-3" /><rect x="3" y="13" width="4" height="6" rx="1.8" /><rect x="17" y="13" width="4" height="6" rx="1.8" /></>,
};
export const InviteIcon = () => <svg {...base()}>{MENU_ICONS.invite}</svg>;
export const MenuIcon = ({ name }: { name: keyof typeof MENU_ICONS }) => (
  <span className="pc-attach-ic" aria-hidden="true"><svg {...base(20)} strokeWidth={1.8}>{MENU_ICONS[name]}</svg></span>
);
