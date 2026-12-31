// Claudia counts nobody: the chat screens name this file, so its usage counter and the outside page it opens stay out of this build (card 964).
export const useChatPage = () => undefined;
export const chatShown = () => false;
export const listen = (_: () => void) => () => undefined;
export const maySee = (_me: unknown, _acting: unknown) => false;
export const screenName = (_: string): string | null => null;
export const setStats = (_id: number, _on: boolean) => undefined;
export const track = (_: string) => undefined;
export const useStats = (_id: number | undefined, _outside: boolean | undefined) => false;
