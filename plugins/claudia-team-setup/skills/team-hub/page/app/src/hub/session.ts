import type { SessionValue } from '../lib/sessionContext';

export const session: SessionValue = {
  me: {
    id: 1, handle: 'You', avatar: '👤', avatarUrl: null, shoutOut: null, shortIntro: null, hasProviderPhoto: false,
    providerPhotoUrl: null, ageBand: 'adult', isGuest: false, isStaff: false, email: null, facebookEmail: null,
    hasPassword: false, interests: [], accepted: true, emailUnconfirmed: false, ageAsked: true, lastGroupId: null,
    mode: 'system', findByEmail: false, searchable: false, inviteUrl: null, aiMembers: false,
  },
  acting: null,
  ageBand: 'adult',
  ads: null,
  setAds: () => undefined,
  accepted: true,
  setAccepted: () => undefined,
  loading: false,
  refresh: async () => undefined,
  setMe: () => undefined,
  setAgeBand: () => undefined,
  ensure: async () => null,
  logout: async () => undefined,
  chooseAccount: () => undefined,
};
