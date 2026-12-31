
export type AgeBand = 'teen' | 'adult';
export type Provider = 'google' | 'apple' | 'facebook' | 'microsoft';

export const REACTIONS = ['👍', '❤️', '😂', '😮', '😢', '🙏'] as const;
export type Reaction = (typeof REACTIONS)[number];

export const AVATAR_EMOJIS = [
  '🐼', '🐨', '🦊', '🐯', '🦁', '🐸', '🐵', '🐧', '🐙', '🦉', '🐢', '🦄',
  '🐳', '🦋', '🐝', '🐞', '🌻', '🌵', '🍀', '🌙', '⭐', '🔥', '🎧', '🎨',
] as const;

export const AVATAR_NAMES: Record<string, string> = {
  '🐼': 'Panda face', '🐨': 'Koala', '🦊': 'Fox', '🐯': 'Tiger face', '🦁': 'Lion', '🐸': 'Frog',
  '🐵': 'Monkey face', '🐧': 'Penguin', '🐙': 'Octopus', '🦉': 'Owl', '🐢': 'Turtle', '🦄': 'Unicorn',
  '🐳': 'Whale', '🦋': 'Butterfly', '🐝': 'Bee', '🐞': 'Ladybird', '🌻': 'Sunflower', '🌵': 'Cactus',
  '🍀': 'Four-leaf clover', '🌙': 'Moon', '⭐': 'Star', '🔥': 'Fire', '🎧': 'Headphones', '🎨': 'Palette',
};

export const HANDLE_RE = /^[A-Za-z0-9_]{3,20}$/;
export const ROOM_ADDRESS = /^[a-z0-9]{1,6}-[2-9bcdfghjkmnpqrstvwxz]{4,6}$/i;
export const APPLE_NAME_MIN_AGE: number | null = 16;
export const GROUP_NAME_MIN = 3;
export const GROUP_NAME_MAX = 40;
export const GROUP_DESC_MAX = 140;
export const GROUP_RULES_MAX = 500;
export const TOPIC_MIN = 2;
export const TOPIC_MAX = 30;
export const TOPIC_DAILY_MAX = 10;
export const graphemes = (s: string): string[] => Array.from(new Intl.Segmenter().segment(s), (x) => x.segment);
export const PASSWORD_MIN = 10;
export const TARGET_REPLY_MAX = 500;
export const SUSPEND_MAX_DAYS = 365;

export function votesNeeded(eligible: number): number {
  return Math.floor(eligible / 2) + 1;
}

export function ageBandFromAge(age: number): AgeBand | null {
  if (age < 16) return null;
  return age < 18 ? 'teen' : 'adult';
}

export const MODES = ['day', 'night', 'system', 'timezone'] as const;
export type Mode = (typeof MODES)[number];

export interface AnonProfile {
  id: number;
  handle: string;
  avatar: string;
  avatarUrl: string | null;
  shortIntro: string | null;
  shoutOut: string | null;
  searchable: boolean;
  stars: number;
  searchAsk?: 'waiting' | 'declined' | null;
}

export interface PublicProfile {
  handle: string;
  avatar: string;
  photo: boolean;
  stars: number;
  shoutOut: string | null;
  shortIntro: string | null;
}

export type PersonFound = Pick<PublicProfile, 'handle' | 'avatar' | 'photo'>;
export const peopleSearch = (typed: string): string | null => /^@?([A-Za-z0-9_]{2,20})$/.exec(typed.trim())?.[1] ?? null;

export const FAMILY_CONTROLS = ['approve', 'notify', 'view', 'none'] as const;
export type FamilyControl = (typeof FAMILY_CONTROLS)[number];
export const SAFETY_SWITCH_LABELS = { searchable: 'Searchable Profile', findByEmail: 'Let people find me by email' } as const;

export const FAMILY_LINE_KEYS = ['parentSaidYes', 'parentSaidYesMessage', 'parentSaidYesAnon', 'headsUpOn', 'headsUpOnAnon', 'headsUpOff', 'headsUpOffAnon', 'headsUpControl', 'headsUpBlocked', 'headsUpBlockedAnon', 'headsUpUnblocked', 'headsUpUnblockedAnon', 'headsUpParentBlocked', 'headsUpParentUnblocked', 'headsUpAdult'] as const;

export const FAMILY_CONTROL_LABELS: Record<FamilyControl, string> = { approve: 'Requires Approval', notify: 'Notify Parent', view: 'View Only', none: 'Independent Child' };

export interface LimitValues {
  accounts: number | null;
  app: number | null;
  guests: number | null;
}

export interface AdminLimits {
  limits: LimitValues;
  counts: { accounts: number; app: number; guests: number };
}

export type Wait = 'app' | 'guests' | null;

export interface Me {
  anon?: AnonProfile;
  id: number;
  handle: string;
  avatar: string;
  avatarUrl: string | null;
  shoutOut: string | null;
  shortIntro: string | null;
  hasProviderPhoto: boolean;
  providerPhotoUrl: string | null;
  ageBand: AgeBand;
  isGuest: boolean;
  isStaff: boolean;
  email: string | null;
  familyAsks?: number;
  familyAskKeys?: string[];
  aiMembers: boolean;
  stars?: StarsState;
  age?: { lockedUntil: string | null; ask: 'waiting' | 'declined' | null };
  facebookEmail: string | null;
  hasPassword: boolean;
  interests: string[];
  accepted: boolean;
  emailUnconfirmed: boolean;
  ageAsked: boolean;
  lastGroupId: number | null;
  mode: Mode;
  findByEmail: boolean;
  searchable: boolean;
  searchAsk?: 'waiting' | 'declined' | null;
  findAsk?: 'waiting' | 'declined' | null;
  needsYes?: true;
  parentSees?: true;
  inviteUrl: string | null;
}

export interface InviteFound {
  found: { id: number; handle: string; avatar: string; avatarUrl: string | null };
  ticket: string;
  contact?: true;
}
export type InviteLookup = InviteFound | { sent: true; chatId?: number } | { pending: true; chatId?: number } | { wait: { handle: string; days: number } };

export type UserStatus = 'active' | 'inactive' | 'offline';

export interface RoomActivity {
  id: number;
  latest: number;
  at: string;
  count?: number;
  actions?: number;
  acts?: string[];
}

export const TERMS_VERSION = 'v8-2026-12';
export const ROOM_CONSENT_VERSION = 'r3-2026-12';
export const REGION_TERMS_VERSIONS: string[] = [];

export interface Interest {
  slug: string;
  label: string;
}

export type JoinAgain = 'ready' | 'waiting' | 'no' | 'no_parent';

export interface GroupSummary {
  anon?: true;
  id: number;
  name: string;
  emoji: string;
  description: string;
  topic: string;
  topicLabel: string;
  members: number;
  online: number;
  teen: boolean;
  joinMode: 'public' | 'invite' | 'hidden' | 'confidential';
  quietDays: number | null;
  isMember: boolean;
  requestPending: boolean;
  muted?: true;
  letIn?: boolean;
  retryAt?: string;
  joinAgain?: JoinAgain;
  pictureUrl: string | null;
}

export interface GroupDetail extends GroupSummary {
  address?: string;
  profiles?: { real: { handle: string; avatarUrl: string | null }; anon: { handle: string; avatarUrl: string | null }; speaking: 'real' | 'anon' };
  rules: string;
  otherProfile?: { needsYes: boolean };
  daysLeft: number | null;
  deletedByVote?: boolean;
  linkVote?: boolean;
}

export type StaffRoom = Pick<GroupDetail, 'id' | 'name' | 'emoji' | 'pictureUrl' | 'topic' | 'topicLabel' | 'description' | 'rules' | 'joinMode'> & { ageBand: AgeBand };

export const BLOCKED_FILE_EXTENSIONS: readonly string[] = ['exe', 'msi', 'bat', 'cmd', 'com', 'scr', 'pif', 'lnk', 'vbs', 'vbe', 'js', 'jse', 'wsf', 'hta', 'ps1', 'jar', 'apk', 'dmg', 'pkg', 'app', 'sh', 'reg', 'dll', 'iso', 'img'];
export const MAX_FILE_BYTES = 10 * 1024 * 1024;
export const SHOUT_OUT_MAX = 150;
export const SHORT_INTRO_MAX = 80;

export interface MemberInfo {
  id: number;
  handle: string;
  avatar: string;
  avatarUrl: string | null;
  shoutOut: string | null;
  status: UserStatus | null;
  muted: boolean;
  accepted: boolean;
  ai: { owner: string | null } | null;
  seeded?: boolean;
  stars?: number;
}

export type DirectState = 'none' | 'waiting' | 'incoming' | 'open' | 'blocked_by_me' | 'blocked_me' | 'gone' | 'declined';

export type DeclineReason = 'unknown' | 'not_interested' | 'wrong_person' | 'other';

export interface DirectSummary {
  invite?: true;
  email?: string;
  reason?: DeclineReason;
  note?: string;
  emailInvite?: true;
  family?: number;
  familyAsk?: number;
  familyKey?: string;
  askOnly?: true;
  checks?: number;
  messageAsks?: MessageAsk[];
  parentAsks?: ParentAsk[];
  askKeys?: string[];
  asks?: number;
  acts?: string[];
  actsCounted?: number;
  actsOnly?: true;
  id: number;
  other: { id: number | null; handle: string | null; avatar: string | null; avatarUrl: string | null; status: UserStatus | null; seeded?: boolean; stars?: number; shoutOut: string | null; shortIntro: string | null };
  state: DirectState;
  unread: boolean;
  count?: number;
  lastAt: string;
  anon?: true;
}

export interface BlockedPerson {
  userId: number;
  handle: string;
  avatar: string;
  avatarUrl: string | null;
  anon?: true;
  ask?: 'waiting' | 'declined';
}

export interface MessageAsk {
  id: number;
  other: string;
  anon?: string;
}

export interface ParentAsk {
  id: number;
  name: string;
}

export interface ParentInvite {
  id: number;
  email: string;
  state: 'waiting' | 'declined';
  declined?: true;
  asking?: true;
  refused?: true;
  againAt?: string;
  never?: true;
}

export interface ParentInvitesView {
  canAddParent: boolean;
  sent: ParentInvite[];
  incoming: { id: number; handle: string; avatar: string }[];
  blocked: { id: number; handle: string; avatar: string }[];
}

export interface FamilyRow {
  id: number;
  state: 'linked' | 'waiting' | 'incoming';
  declined?: true;
  againAt?: string;
  never?: true;
  noAnswer?: true;
  handle: string | null;
  avatar: string | null;
  avatarUrl: string | null;
  email: string | null;
  notices?: string[];
  ageAsk?: { to: AgeBand; from?: string; undated?: true };
  searchAsk?: { from?: string; undated?: true };
  findByEmail?: true;
  findAsk?: true;
  adult?: true;
  control?: FamilyControl;
  searchable?: true;
  anonSearchAsk?: { name: string; from?: string; undated?: true };
  anonSearchable?: string;
  parentAsks?: ParentAsk[];
  childBlocked?: Omit<BlockedPerson, 'avatarUrl' | 'ask'>[];
  unblockAsks?: { id: number; name: string; anon?: string }[];
  anon?: { handle: string; avatar: string; avatarUrl: string | null };
  messageAsks?: MessageAsk[];
}

export interface MessageAsk {
  id: number;
  other: string;
  anon?: string;
}

export interface ParentAsk {
  id: number;
  name: string;
}

export interface ParentInvite {
  id: number;
  email: string;
  state: 'waiting' | 'declined';
  declined?: true;
  asking?: true;
  refused?: true;
  againAt?: string;
  never?: true;
}

export interface ParentInvitesView {
  canAddParent: boolean;
  sent: ParentInvite[];
  incoming: { id: number; handle: string; avatar: string }[];
  blocked: { id: number; handle: string; avatar: string }[];
}

export interface FamilyBlocked {
  id: number;
  handle: string;
  avatar: string;
  reportId?: number;
}

export interface FamilyView {
  canAddChild: boolean;
  parents: FamilyRow[];
  parentHolds?: true;
  children: FamilyRow[];
  coParents: { handle: string; avatar: string; children: { handle: string; avatar: string }[] }[];
  blocked: FamilyBlocked[];
}

export interface RoomEmailInviteView {
  id: number;
  email: string;
  state: 'waiting' | 'declined';
  reason?: DeclineReason;
  note?: string;
}

export interface DirectView extends DirectSummary {
  muted: boolean;
  accepted: boolean;
  opened: boolean;
  parentAsk?: 'waiting' | 'no';
  parentChecks?: { linkId: number; inviteId: number; child: string }[];
}

export interface LinkPreview {
  url: string;
  title: string;
  text: string | null;
  site: string;
  picture: string | null;
}

export interface ActingInfo {
  id: number;
  handle: string;
  secondsLeft: number;
  viewOnly: boolean;
  mode: 'view' | 'act';
}

export const TAG_ALL = 0;

export interface MessageInfo {
  tags?: { id: number; pos: number; len: number }[];
  clientId?: string;
  byStaff?: true;
  id: number;
  userId: number | null;
  handle: string | null;
  avatar: string | null;
  avatarUrl: string | null;
  body: string | null;
  replyTo: { id: number; handle: string | null; body: string | null; deleted: boolean; removedByStaff: boolean; hidden?: true; before?: true; kind?: 'upload' | 'video' | 'gif' } | null;
  editedAt?: string;
  earlier?: { text: string; at: string }[];
  media: { url: string; alt: string; kind: 'upload' | 'gif' | 'video' | 'file'; source?: 'giphy' | 'tenor'; nudity: boolean; fullUrl?: string; posterUrl?: string  ; name?: string; bytes?: number  ; width?: number; height?: number   } | null;
  mediaHidden: boolean;
  preview?: LinkPreview;
  videoHidden?: true;
  isVoteReply: boolean;
  send?: string;
  reactions: { emoji: string; count: number; mine: boolean }[];
  createdAt: string;
  deleted: boolean;
  reportable: boolean;
  removedByStaff: boolean;
  removal: { reason: StaffRemovalReason; note: string | null } | null;
  ai: { owner: string | null } | null;
}

export interface HistoryCheckRequest {
  limit?: number;
  have: [number, string][];
}

export interface HistoryCheckResponse {
  ids: number[];
  messages: MessageInfo[];
  lines?: ChatEvent[];
  more: boolean;
  cursor: number;
  lastReadEventId: number;
}

export function messageCode(m: MessageInfo): string {
  const text = JSON.stringify(m, (k, v: unknown) =>
    k === 'clientId' ? undefined : v && typeof v === 'object' && !Array.isArray(v) ? Object.fromEntries(Object.keys(v).sort().map((key) => [key, (v as Record<string, unknown>)[key]])) : v,
  );
  let a = 0xdeadbeef;
  let b = 0x41c6ce57;
  for (let i = 0; i < text.length; i++) {
    const c = text.charCodeAt(i);
    a = Math.imul(a ^ c, 2654435761);
    b = Math.imul(b ^ c, 1597334677);
  }
  a = Math.imul(a ^ (a >>> 16), 2246822507) ^ Math.imul(b ^ (b >>> 13), 3266489909);
  b = Math.imul(b ^ (b >>> 16), 2246822507) ^ Math.imul(a ^ (a >>> 13), 3266489909);
  return (4294967296 * (2097151 & b) + (a >>> 0)).toString(36);
}

export interface VoteInfo {
  id: number;
  targetUserId: number;
  targetHandle: string;
  reason: string | null;
  endsAt: string;
  removeCount: number;
  keepCount: number;
  needed: number;
  myChoice: 'remove' | 'keep' | null;
  targetReplied: boolean;
  mine?: true;
  canVote?: false;
  closed: boolean;
  outcome: 'removed' | 'kept' | null;
}

export interface RoomEditInfo {
  id: number;
  byHandle: string | null;
  changes: {
    name?: { from: string; to: string };
    look?: { from: { emoji: string; pictureUrl: string | null }; to: { emoji: string; pictureUrl: string | null } };
    topic?: { from: string; to: string };
    description?: { from: string; to: string };
    rules?: { from: string; to: string };
    joinMode?: { from: 'public' | 'invite' | 'hidden' | 'confidential'; to: 'public' | 'invite' | 'hidden' | 'confidential' };
    background?: { from: string | null; to: string | null };
    delete?: true;
    newLink?: true;
  };
  endsAt: string;
  yes: number;
  needed: number;
  canVote: boolean;
  myChoice: 'yes' | 'no' | null;
  mine?: true;
}

export interface AiNotice {
  id: number;
  ai: string;
  room: string;
  roomId: number;
  state: 'waiting' | 'member';
  at: string;
}

export interface JoinRequestInfo {
  id: number;
  userId: number;
  handle: string;
  kind: 'rejoin' | 'ask_to_join' | 'ask_for_invite' | 'ai_invite';
  proposer: string | null;
  yes: number;
  needed: number;
  iSaidYes: boolean;
  mine?: true;
  message: string | null;
  no: number;
  iSaidNo: boolean;
  questions: { id: number; handle: string; question: string; answer: string | null }[];
  closed: boolean;
  outcome: 'accepted' | 'cancelled' | null;
}

export interface ChatEvent {
  id: number;
  type: string;
  payload: Record<string, unknown>;
  createdAt: string;
  from?: 'me' | 'muted' | 'other';
}

export interface ChildRequestCard {
  id: number;
  kind: 'join_again' | 'entry';
  roomId: number;
  room: string;
  state: 'asked' | 'yes' | 'no';
  child: string;
  askedAt: string;
  answeredAt?: string;
  link?: number;
  from?: string;
  undated?: true;
  by?: string;
  mine?: 'yes' | 'no';
  canStill?: string[];
  invited?: true;
  parents?: number;
  room_vote?: 'waiting' | 'in' | 'no' | 'cancelled' | 'ended';
}

export interface SyncResponse {
  events: ChatEvent[];
  messages: MessageInfo[];
  lastEventId: number;
  online: number;
  members: number;
  vote: VoteInfo | null;
  edit: RoomEditInfo | null;
  background?: string | null;
  deletion?: { endsAt: string } | null;
  deletedByVote?: boolean;
  requests: JoinRequestInfo[];
  statuses: { id: number; status: UserStatus; read?: number; typing?: true }[];
  myState: 'member' | 'removed' | 'not_member' | 'deleted';
  typing?: true;
  anon?: true;
  myRemoval?: { staff: boolean; replied: boolean; direct?: boolean };
  canJoin?: boolean;
  joinAs?: 'real' | 'anon' | 'either';
  retryAt?: string;
  joinAgain?: JoinAgain;
  childRequests?: ChildRequestCard[];
  parentNeeded?: true;
  myRequest: { kind: 'rejoin' | 'ask_to_join' | 'ask_for_invite' | 'ai_invite';   parent?: 'waiting' | 'no';   invited?: true; state: 'pending' | 'accepted' | 'cancelled' | 'declined'; message?: string | null; questions?: { id: number; question: string; answer: string | null }[] } | null;
}

export function withLine<T>(items: T[], line: T, at: string, sentAt: (item: T) => string | undefined): T[] {
  const i = items.findIndex((x) => Date.parse(sentAt(x) ?? '') >= Date.parse(at));
  return i < 0 ? [...items, line] : [...items.slice(0, i), line, ...items.slice(i)];
}

export const STAFF_REMOVAL_REASONS = ['child_safety', 'intimate_image', 'sexual', 'threats', 'illegal', 'spam', 'other'] as const;
export type StaffRemovalReason = (typeof STAFF_REMOVAL_REASONS)[number];

export type ReportReason = 'child_safety' | 'threats' | 'sexual' | 'illegal' | 'spam' | 'other';

export function findLinks(text: string): { start: number; end: number; href: string }[] {
  const out: { start: number; end: number; href: string }[] = [];
  for (const m of text.matchAll(/\b(?:https?:\/\/|www\.)[^\s<>"']+/gi)) {
    let end = m[0].length;
    while (end > 0 && '.,!?;:)]\'"'.includes(m[0][end - 1]!)) end--;
    const found = m[0].slice(0, end);
    const href = /^www\./i.test(found) ? `https://${found}` : found;
    if (!/^https?:\/\/[^/?#@]+(?:[/?#]|$)/i.test(href)) continue;
    out.push({ start: m.index, end: m.index + end, href });
  }
  return out;
}

export const firstLink = (text: string | null) => (text ? (findLinks(text)[0]?.href ?? null) : null);

const EMAIL_RE = /^[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+)*@(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,}$/;
export const isEmail = (s: string) => s.length <= 254 && s.split('@')[0]!.length <= 64 && EMAIL_RE.test(s);

export type AdsMode = 'mock' | 'provider';
export interface AdsState {
  mode: AdsMode;
  load: boolean;
  ask: boolean;
  choices: 'cookie' | 'privacy' | 'none';
  choice: 'yes' | 'no' | null;
  gpc: boolean;
  held?: 'yes' | 'no';
}
export const ADS_CONSENT_COUNTRIES: readonly string[] = 'AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE IS LI NO GB CH RE GP MQ GF YT MF AX'.split(' ');
export const ADS_OPTOUT_COUNTRIES: readonly string[] = ['US', 'PR', 'GU', 'VI', 'AS', 'MP'];
export const ADS_OPTOUT_DAYS = 365;

export const STAR_ONCE = [
  'sign_up', 'first_message', 'first_room', 'first_invite', 'friend_joined', 'room_invite', 'enter_room', 'say_hi',
  'picture', 'shout_out', 'short_intro', 'username', 'mode', 'background', 'reply', 'react', 'send_picture', 'send_gif',
  'send_file', 'edit', 'mention', 'direct_chat', 'request_accepted', 'request_accept', 'mute', 'contact', 'family',
  'join_link', 'ask_enter', 'vote', 'email', 'second_sign_in', 'incognito', 'notifications',
] as const;
export const STAR_LEVELS = { days: [3, 7, 14, 30, 60, 100], streak: [3, 7, 14, 30], hours: [1, 3, 6, 12] } as const;
export type StarGroup = keyof typeof STAR_LEVELS;
export type StarOnce = (typeof STAR_ONCE)[number];
export type StarKey = StarOnce | { [G in StarGroup]: `${G}_${(typeof STAR_LEVELS)[G][number]}` }[StarGroup];
export interface StarsState {
  total: number;
  done: string[];
  unseen: { key: string; at: string }[];
}
export interface StarList {
  total: number;
  earned: { key: string }[];
}
export interface MyStars extends StarList {
  earned: { key: string; at: string }[];
  progress: { days: number; streak: number; activeMinutes: number };
}

export interface SupportLine {
  seq: number;
  team: boolean;
  text: string;
  createdAt: string;
  byStaff?: true;
  auto?: true;
}
export interface SupportAdminLine extends SupportLine {
  answeredBy?: string | null;
}
export interface SupportMine {
  unread: number;
  lastAt: string;
}
export interface SupportRow {
  id: number;
  nameless?: true;
  name: string;
  guest: boolean;
  avatar: string;
  avatarUrl: string | null;
  preview: string;
  unanswered: boolean;
  count?: number;
  lastAt: string;
}

