// Claudia keeps no chat in the browser: her messages stay in the hub, so nothing is saved, read or opened here (card 944).
import type { MessageInfo } from '@app/shared';

export interface SavedChat { id: number; messages: MessageInfo[]; more: boolean; checkedAt: number }

export const ownerKey = () => null;
export const setOwner = async () => undefined;
export const holdSaved = async () => undefined;
export const wipeSaved = async () => undefined;
export const askWho = <T>(ask: () => Promise<T>) => ask();
export const readSaved = async (_: number): Promise<SavedChat | null> => null;
export const saveSoon = (_: SavedChat) => undefined;
export const dropSaved = async (_: number) => undefined;
export const keepSaved = async (_: number[]) => undefined;
