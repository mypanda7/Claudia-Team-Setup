const drafts = new Map<number, string>();
export const draftOf = (chatId: number) => drafts.get(chatId) ?? '';
export const keepDraft = (chatId: number, text: string) => void (text ? drafts.set(chatId, text) : drafts.delete(chatId));
