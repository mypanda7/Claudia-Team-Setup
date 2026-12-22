// Claudia runs no photo check: there is no model in this build, so a picture is never flagged.
export type PhotoCheck = 'ok' | 'flagged' | 'checking' | 'unchecked';

export const usePhotoCheck = (url: string | null): PhotoCheck => (url ? 'unchecked' : 'ok');
