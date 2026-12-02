// The access token lives only in memory (never localStorage), so injected scripts can't steal a
// long-lived credential. The refresh token is an httpOnly cookie that JavaScript cannot read.
let accessToken: string | null = null;
let currentOrgId: number | null = null;
let onSessionExpired: (() => void) | null = null;

export const getAccessToken = () => accessToken;
export const setAccessToken = (token: string | null) => {
  accessToken = token;
};
export const setSessionExpiredHandler = (handler: (() => void) | null) => {
  onSessionExpired = handler;
};
export const notifySessionExpired = () => onSessionExpired?.();

export const getCurrentOrgId = () => currentOrgId;
export const setCurrentOrgId = (id: number | null) => {
  currentOrgId = id;
};
