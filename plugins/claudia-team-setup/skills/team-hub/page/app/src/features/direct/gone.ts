export const cancelledOnScreen = (state: string, shown: boolean, whyOpen: boolean) => state === 'none' && shown && !whyOpen;
