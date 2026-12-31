import {
  deletePushSubscription,
  detachPushSubscription,
  getPushSubscriptionStatus,
  savePushSubscription,
  type PushDevicePreferences,
} from '@/lib/api';

const MANAGEMENT_TOKEN_KEY = 'pgknma-push-management-token-v1';

export const defaultPushDevicePreferences: PushDevicePreferences = {
  general_enabled: true,
  posts_enabled: true,
  events_enabled: true,
  polls_enabled: true,
  memes_enabled: true,
  changelog_enabled: true,
};

const getManagementToken = () => localStorage.getItem(MANAGEMENT_TOKEN_KEY) || '';

const rememberManagementToken = (token?: string) => {
  if (token) localStorage.setItem(MANAGEMENT_TOKEN_KEY, token);
};

/** On an iPhone and an iPad a site may send notifications only when it is opened from the home screen. */
export const needsHomeScreenForPush = () => (
  !isPushSupported() && (/iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1))
);

export const isPushSupported = () => (
  typeof window !== 'undefined'
  && 'serviceWorker' in navigator
  && 'PushManager' in window
  && 'Notification' in window
);

const urlBase64ToUint8Array = (value: string) => {
  const padding = '='.repeat((4 - (value.length % 4)) % 4);
  const base64 = (value + padding).replace(/-/g, '+').replace(/_/g, '/');
  const raw = window.atob(base64);
  return Uint8Array.from(raw, (character) => character.charCodeAt(0));
};

const subscriptionPayload = (subscription: PushSubscription) => {
  const json = subscription.toJSON();
  const p256dh = json.keys?.p256dh;
  const auth = json.keys?.auth;
  if (!json.endpoint || !p256dh || !auth) {
    throw new Error('Браузърът не успя да включи известията. Обновете го или опитайте с друг.');
  }
  return { endpoint: json.endpoint, p256dh, auth };
};

export async function currentPushSubscription() {
  if (!isPushSupported()) return null;
  // Not `serviceWorker.ready`: it never resolves without a worker, which would hang signing out.
  const registration = await navigator.serviceWorker.getRegistration();
  return registration ? registration.pushManager.getSubscription() : null;
}

export async function currentPushRegistration() {
  const subscription = await currentPushSubscription();
  if (!subscription) return { subscription: null, registered: false };
  const status = await getPushSubscriptionStatus(subscription.endpoint, getManagementToken());
  return { subscription, registered: status.subscribed, status };
}

/** Chrome gives this address when an old subscription is over. Nothing can be sent there any more. */
const isOver = ({ endpoint }: PushSubscription) => new URL(endpoint).hostname.endsWith('.invalid');

export async function subscribeToPush(
  publicKey: string,
  preferences: PushDevicePreferences = defaultPushDevicePreferences,
) {
  if (!isPushSupported()) throw new Error('Този браузър не поддържа известия. Опитайте с Chrome, Edge или Firefox.');
  if (!publicKey) {
    throw new Error('Известията още не са включени за сайта.');
  }

  // Keep the permission prompt directly inside the user's click gesture.
  const permission = await Notification.requestPermission();
  if (permission !== 'granted') {
    throw new Error('Известията са забранени за този сайт. Разрешете ги от катинарчето до адреса и опитайте пак.');
  }

  const registration = await navigator.serviceWorker.ready;
  let existing = await registration.pushManager.getSubscription();
  if (existing && isOver(existing)) {
    await existing.unsubscribe().catch(() => false);
    existing = null;
  }
  const subscription = existing ?? await registration.pushManager.subscribe({
    userVisibleOnly: true,
    applicationServerKey: urlBase64ToUint8Array(publicKey),
  }).catch((error: unknown) => {
    console.error('Push subscription failed:', error);
    throw new Error('Браузърът не успя да включи известията. Обновете го или опитайте с друг.');
  });
  try {
    const response = await savePushSubscription({
      ...subscriptionPayload(subscription),
      ...preferences,
      management_token: getManagementToken(),
    });
    rememberManagementToken(response.management_token);
  } catch (error) {
    // A newly-created local subscription must not look active when the server
    // failed to associate it with the authenticated account.
    if (!existing) await subscription.unsubscribe().catch(() => false);
    throw error;
  }
  return subscription;
}

export async function unsubscribeFromPush() {
  const subscription = await currentPushSubscription();
  if (!subscription) return;
  await deletePushSubscription(subscription.endpoint, getManagementToken());
  await subscription.unsubscribe();
  localStorage.removeItem(MANAGEMENT_TOKEN_KEY);
}

export async function updatePushDevicePreferences(preferences: PushDevicePreferences) {
  const subscription = await currentPushSubscription();
  if (!subscription) throw new Error('На това устройство няма активен Push абонамент.');
  const response = await savePushSubscription({
    ...subscriptionPayload(subscription),
    ...preferences,
    management_token: getManagementToken(),
  });
  rememberManagementToken(response.management_token);
  return response;
}

export async function syncCurrentPushSubscription() {
  const subscription = await currentPushSubscription();
  if (!subscription || Notification.permission !== 'granted') return false;
  const response = await savePushSubscription({
    ...subscriptionPayload(subscription),
    management_token: getManagementToken(),
  });
  rememberManagementToken(response.management_token);
  return true;
}

export async function detachCurrentPushSubscription() {
  const subscription = await currentPushSubscription();
  if (!subscription) return;
  const response = await detachPushSubscription(subscription.endpoint, getManagementToken());
  rememberManagementToken(response.management_token);
}
